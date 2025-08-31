import fitz
import google.generativeai as genai
from sentence_transformers import SentenceTransformer
import faiss
import re
import json
import pandas as pd
from openpyxl.styles import Font
import sys

# CONFIGURATION
GEMINI_API_KEY = "AIzaSyDDsCVEbLTGlAhULhCD9vQrDIuJj7Gn3m8"
genai.configure(api_key=GEMINI_API_KEY)

PDF_PATH = sys.argv[1]
OUTPUT_TXT = "Rag/NewOutputs/MiniUart_verifcationplan.txt"
OUTPUT_multisheet_XLSX = "Rag/NewOutputs/MiniUart_verifcationplan.xlsx"
OUTPUT_JSON = "Rag/NewOutputs/MiniUart_verifcationplan.json"
FEATURE_LIST_TXT = "Rag/NewOutputs/MiniUart_extracted_features.txt"
COVERED_CHUNKS_TXT = "Rag/NewOutputs/MiniUart_covered_chunks.txt"


MODEL_NAME = "all-MiniLM-L6-v2"

# CHUNKING
def load_pdf_chunks(path, chunk_size=500):
    """Load the PDF and split text into chunks with page & line tracking."""
    doc = fitz.open(path)
    chunks = []
    chunk_metadata = []

    for page_num, page in enumerate(doc, start=1):
        lines = page.get_text("text").splitlines()
        current_chunk = ""
        start_line = 1

        for i, line in enumerate(lines, start=1):
            if len(current_chunk) + len(line) + 1 <= chunk_size:
                current_chunk += line + "\n"
            else:
                chunks.append(current_chunk.strip())
                chunk_metadata.append({
                    "page": page_num,
                    "start_line": start_line,
                    "end_line": i - 1
                })
                current_chunk = line + "\n"
                start_line = i

        if current_chunk.strip():
            chunks.append(current_chunk.strip())
            chunk_metadata.append({
                "page": page_num,
                "start_line": start_line,
                "end_line": len(lines)
            })

    return chunks, chunk_metadata

# EMBED
def embed_texts(texts):
    model = SentenceTransformer(MODEL_NAME)
    embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
    return embeddings, model

# FAISS RETRIEVAL
def retrieve_chunks_faiss(query, chunk_embeddings, chunks, embedder, top_k=15):
    """Return top_k chunks with their ID, score and text."""
    dim = chunk_embeddings.shape[1]
    index = faiss.IndexFlatIP(dim)
    index.add(chunk_embeddings)

    query_embedding = embedder.encode([query], convert_to_numpy=True, normalize_embeddings=True)
    distances, indexes = index.search(query_embedding, top_k)

    retrieved = []
    for score, idx in zip(distances[0], indexes[0]):
        retrieved.append({"chunk_id": idx, "score": float(score), "text": chunks[idx]})
    return retrieved

# FEATURE EXTRACTION
def extract_features_from_spec(full_text):
    prompt = f"""
You are a hardware verification expert.
From the following UART specification document text, extract **all distinct features** that should be verified in a UVM-based testbench.
Return them as a **Python list of strings**, one string per feature.
Avoid duplicates and ensure completeness.

⚠️ Important instructions:
- Each feature should be written as a **clear, descriptive phrase** that preserves the original wording 
  from the specification as much as possible. 
- Avoid vague or overly short names like "Baud Rate" — instead use "Baud rate configuration and 
  error handling".
- Make sure each feature name is **self-contained** and carries enough context so that when it is 
  used for FAISS retrieval on the same document, the correct section is always retrieved.
- Avoid duplicates, merge closely related items into one comprehensive feature.
- Return the result as a **Python list of strings**, one string per feature.

Spec document:
{full_text}
"""
    try:
        model = genai.GenerativeModel("models/gemini-2.0-flash")
        response = model.generate_content(prompt)
        response_text = response.text.strip()

        feature_list = re.findall(r'"(.*?)"', response_text)
        if not feature_list:
            feature_list = [
                line.strip("-*• ").strip()
                for line in response_text.splitlines()
                if line.strip()
            ]
        return feature_list
    except Exception as e:
        print("Error extracting features:", e)
        return []

def validate_and_update_features(full_text, feature_file_path):
    """Validate features and append missing ones."""
    print("Reading extracted features...")
    try:
        with open(feature_file_path, "r") as f:
            extracted_features = [line.strip() for line in f if line.strip()]
    except FileNotFoundError:
        print("Feature file not found!")
        return

    print("Validating extracted features with Gemini...")
    missing_features = validate_extracted_features(full_text, extracted_features)

    if missing_features:
        print(f"Missing {len(missing_features)} features. Updating feature file...")
        with open(feature_file_path, "a") as f:
            for feature in missing_features:
                f.write(f"{feature}\n")
        print("Feature file updated with missing entries.")
    else:
        print("All features are validated. Nothing is missing.")

def validate_extracted_features(full_text, extracted_features):
    prompt = f"""
You are a hardware verification expert.

The following is a list of UART features previously extracted from a specification document:

{json.dumps(extracted_features, indent=2)}

Carefully review the **entire specification text** below and determine:
1. If any important verification features are **missing** from the extracted list.
2. If yes, provide the missing features as **self-contained, descriptive phrases** 
   (keeping wording close to the spec, so that FAISS retrieval from the spec will match correctly).
3. Do not repeat features already in the list.
4. Return the response strictly as a **Python list of strings**, where each string is a missing feature. 
   If nothing is missing, return an empty list [].

Specification text:
{full_text}
"""
    try:
        model = genai.GenerativeModel("models/gemini-2.0-flash")
        response = model.generate_content(prompt)
        response_text = response.text.strip()

        missing_features = re.findall(r'"(.*?)"', response_text)
        if not missing_features:
            missing_features = [
                line.strip("-*• ").strip()
                for line in response_text.splitlines()
                if line.strip() and not line.startswith("```")
            ]
            missing_features = [f for f in missing_features if len(f) > 3]
        return missing_features
    except Exception as e:
        print("Error during validation:", e)
        return []


def ask_gemini_once(context, query):
    """Ask Gemini once for updated JSON structured verification plan entry."""
    prompt = f"""
You are an expert UVM verification engineer verifying a UART IP block.

Based on the following UART specification:

{context}

Please generate a **single verification plan entry** for the feature: "{query}".
Make the plan **detailed, complete, and test-case–oriented**.

🔹 **Mandatory Rules:**
1. In "Test Type", only list "constrained random" unless the spec explicitly requires directed testing.
2. In "Register Value Coverage":
   - Include **low range**, **mid range**, **high range**, **[0:1] edge case**, and **max (255)** bins.
   - Include WREN-related bins (e.g., `wb_we_bins`) and Address bins (`wb_addr_bins`).
   - Include cross coverage between WREN and address.
   - **Each bin and cross_coverage entry must include a "description" field** describing its verification purpose.
3. Add a **"Test Cases"** array — each test case must have:
   - A **unique, descriptive name** (this will be used as a heading in the report).
   - Scenario/Description
   - Traceability (test name, sequence name, agent, covergroup)
   - Inputs
   - Expected Outputs
   - Steps
   - Constraints
   - Scoreboard/Checker expectations
4. The `"Test Case Coverage"` field must be a **comma-separated list of the test case names** from the `"Test Cases"` array.
5. Add a **"Scoreboard and Checker"** section to explain:
   - What the scoreboard checks (register updates, data integrity, protocol handshake, etc.).
   - Any special checkers to be implemented (timing, error detection).
   - Ensure `"scoreboard_checks"` in each test case matches relevant items from `"Scoreboard and Checker"`.
6. In `"Port Information"`:
   - Provide consistent, table-friendly values (avoid commas inside single cells).
   - Use numeric widths without extra words (e.g., `"8"` not `"8-bit wide"`).
   - Avoid multi-line strings.
7. Keep the JSON schema structure **exactly as below** but **populate it fully and precisely**.

Use this exact JSON format:
{{
"Spec Version": "<spec version or revision number>",
"Requirement Location": "<section/page/line in spec if available>",
"Feature": "<feature name>",
"Sub Feature": "<if applicable>",
"Description": "<brief technical description of the feature>",  
"Verification Goal": "<what to verify>",
"UVM Components Involved": "<UVM components>",  
"Pass/Fail Criteria": "<expected behavior>", 
"Test Type": "<only constrained random unless directed is explicitly required>",  
"Coverage Method": "<functional, code, assertion, covergroups, coverpoints, etc.>",  

"Port Information": [
    {{
        "name": "<signal name>",
        "direction": "<input/output/inout>",
        "width": "<bit width>",
        "description": "<brief description>",
        "randomization": "<yes/no/constraints>",
        "constraints": "<value constraints or illegal values>",
        "related_test_types": "<list of test types using this port>"
    }}
],

"Sequences Coverage": "<list of sequences/scenarios that must be covered>",  

"Register Value Coverage": {{
    "covergroups": "<covergroup name(s)>",
    "valid_values": "<list of valid register values>",
    "invalid_values": "<list of invalid register values>",
    "bins": [
        {{"bin_name": "low_range", "values": "[0:63]", "type": "range", "description": "<purpose>"}},
        {{"bin_name": "mid_range", "values": "[64:191]", "type": "range", "description": "<purpose>"}},
        {{"bin_name": "high_range", "values": "[192:254]", "type": "range", "description": "<purpose>"}},
        {{"bin_name": "edge_case_min", "values": "[0:1]", "type": "range", "description": "<purpose>"}},
        {{"bin_name": "edge_case_max", "values": "255", "type": "single", "description": "<purpose>"}},
        {{"bin_name": "wren_values", "values": "[0,1]", "type": "single", "description": "<purpose>"}},
        {{"bin_name": "address_values", "values": "[0,1,2,3]", "type": "single", "description": "<purpose>"}}
    ],
    "cross_coverage": [
        {{"cross_name": "wren_addr_cross", "description": "Cross coverage of write enable and register addresses"}}
    ]
}},

"Traceability": {{
    "test_name": "<related test name>",
    "sequence_name": "<related sequence name>",
    "agent_name": "<agent that drives/checks this>",
    "covergroup_name": "<covergroup capturing coverage>"
}},

"Test Case Coverage": "<comma-separated list of test case names>",

"Test Cases": [
    {{
        "name": "<test case name>",
        "scenario": "<brief scenario description>",
        "traceability": {{
            "test_name": "<test name>",
            "sequence_name": "<sequence name>",
            "agent_name": "<agent>",
            "covergroup_name": "<covergroup>"
        }},
        "inputs": "<list of inputs used in the test>",
        "expected_outputs": "<expected outputs>",
        "steps": "<step-by-step execution plan>",
        "constraints": "<input constraints>",
        "scoreboard_checks": "<what the scoreboard will check for this test>"
    }}
],

"Target Register and Justification": "<register(s) to configure or observe>",
"Link to Coverage": "<coverage report or tag>",  

"Testcase Range": {{
    "min": "<minimal case>",
    "mid": "<nominal case>",
    "max": "<stress case>"
}}, 

"Testcase Design": "<how to design the test>", 
"Testcase Steps": "<step-by-step instructions>",
"Testcase Inputs": "<input values>",
"Testcase Outputs": "<expected outputs>",
"Constraints": "<input constraints for hitting edge cases>",
"Randomization Constraints and Rationale": "<constraints or value ranges>",
"Sequence Implementation Notes": "<how UVM sequences will target this feature>",

"Scoreboard and Checker": {{
    "scoreboard_checks": "<detailed checks performed by scoreboard>",
    "new_checkers": "<list of special checkers and their purpose>"
}}
}}

Only return valid JSON. No explanations, no extra text.
"""
    try:
        model = genai.GenerativeModel("models/gemini-2.0-flash")
        response = model.generate_content(prompt)
        text = response.text.strip()
        if text.startswith("```json"):
            text = text.replace("```json", "").replace("```", "").strip()
        return json.loads(text)
    except Exception as e:
        print(f"Error from Gemini for feature '{query}':", e)
        return None

def json_to_markdown(entry):
    """Convert verification plan JSON entry into Excel-friendly Markdown tables."""
    reg_cov = entry.get("Register Value Coverage", {})
    testcase_range = entry.get("Testcase Range", {})
    trace = entry.get("Traceability", {})
    bins = reg_cov.get("bins", [])
    crosses = reg_cov.get("cross_coverage", [])
    ports = entry.get("Port Information", [])
    test_cases = entry.get("Test Cases", [])
    scoreboard = entry.get("Scoreboard and Checker", {})

    # Format bins
    bins_md = "\n".join([f"- **{b.get('bin_name')}**: {b.get('values')} ({b.get('type')})"
                         for b in bins])

    # Format cross coverage
    crosses_md = "\n".join([f"- **{c.get('cross_name')}**: {c.get('description')}"
                            for c in crosses])

    # Format ports as a table
    if ports:
        ports_md = "| Name | Direction | Width | Description | Randomization | Constraints | Related Test Types |\n"
        ports_md += "|------|-----------|-------|-------------|---------------|-------------|--------------------|\n"
        for p in ports:
            ports_md += f"| {p.get('name', '')} | {p.get('direction', '')} | {p.get('width', '')} | {p.get('description', '')} | {p.get('randomization', '')} | {p.get('constraints', '')} | {p.get('related_test_types', '')} |\n"
    else:
        ports_md = "N/A"

    # Format test cases as tables
    test_cases_md = "\n\n".join([
        f"#### {tc.get('name', '')}\n"
        f"| Field | Details |\n"
        f"|-------|---------|\n"
        f"| Scenario | {tc.get('scenario', '')} |\n"
        f"| Traceability | Test: {tc.get('traceability', {}).get('test_name', '')}, "
        f"Sequence: {tc.get('traceability', {}).get('sequence_name', '')}, "
        f"Agent: {tc.get('traceability', {}).get('agent_name', '')}, "
        f"Covergroup: {tc.get('traceability', {}).get('covergroup_name', '')} |\n"
        f"| Inputs | {tc.get('inputs', '')} |\n"
        f"| Expected Outputs | {tc.get('expected_outputs', '')} |\n"
        f"| Steps | {tc.get('steps', '')} |\n"
        f"| Constraints | {tc.get('constraints', '')} |\n"
        f"| Scoreboard Checks | {tc.get('scoreboard_checks', '')} |"
        for tc in test_cases
    ])

    return f"""### Feature: {entry.get('Feature', '')}
**Spec Version:** {entry.get('Spec Version', '')}  
**Requirement Location:** {entry.get('Requirement Location', '')}  
**Sub Feature:** {entry.get('Sub Feature', '')}  
**Description:** {entry.get('Description', '')}  
**Verification Goal:** {entry.get('Verification Goal', '')}  
**UVM Components Involved:** {entry.get('UVM Components Involved', '')}  
**Pass/Fail Criteria:** {entry.get('Pass/Fail Criteria', '')}  
**Test Type:** {entry.get('Test Type', '')}  
**Coverage Method:** {entry.get('Coverage Method', '')}  

**Port Information:**  
{ports_md}

**Sequences Coverage:** {entry.get('Sequences Coverage', '')}  

**Register Value Coverage:**  
- Covergroups: {reg_cov.get('covergroups', '')}  
- Valid Values: {reg_cov.get('valid_values', '')}  
- Invalid Values: {reg_cov.get('invalid_values', '')}  
**Bins:**  
{bins_md if bins_md else 'N/A'}

**Cross Coverage:**  
{crosses_md if crosses_md else 'N/A'}

**Traceability:**  
- Test: {trace.get('test_name', '')}  
- Sequence: {trace.get('sequence_name', '')}  
- Agent: {trace.get('agent_name', '')}  
- Covergroup: {trace.get('covergroup_name', '')}  

**Test Case Coverage:** {entry.get('Test Case Coverage', '')}  
**Target Register and Justification:** {entry.get('Target Register and Justification', '')}  
**Link to Coverage:** {entry.get('Link to Coverage', '')}  

**Test Case Range (Min/Mid/Max):** {testcase_range.get('min', '')} / {testcase_range.get('mid', '')} / {testcase_range.get('max', '')}  

**Testcase Design:** {entry.get('Testcase Design', '')}  
**Testcase Steps:** {entry.get('Testcase Steps', '')}  
**Testcase Inputs:** {entry.get('Testcase Inputs', '')}  
**Testcase Outputs:** {entry.get('Testcase Outputs', '')}  
**Constraints:** {entry.get('Constraints', '')}  
**Randomization Constraints and Rationale:** {entry.get('Randomization Constraints and Rationale', '')}  
**Sequence Implementation Notes:** {entry.get('Sequence Implementation Notes', '')}  

### Test Cases:
{test_cases_md if test_cases_md else 'N/A'}

### Scoreboard and Checker:
- **Scoreboard Checks:** {scoreboard.get('scoreboard_checks', '')}  
- **New Checkers:** {scoreboard.get('new_checkers', '')}  
"""


def export_verification_plan_multisheet(plan_data_list, coverage_rows, output_file):
    """
    Export verification plans to a multi-sheet Excel file with clickable links.
    Includes Verification Plan, Port Information, Test Cases, PDF Coverage, and Register Value Coverage.

    plan_data_list: list of JSON dicts (each representing one verification plan entry)
    coverage_rows: list of dicts with PDF coverage info
    output_file: output Excel file path
    """

    verification_plan_rows = []
    port_rows = []
    testcase_rows = []
    register_rows = []

    # Map feature -> first row in coverage_rows (for hyperlink to PDF Coverage)
    feature_to_pdf_row = {}
    for idx, cov in enumerate(coverage_rows, start=2):  # row 1 is header in Excel
        features = [f.strip() for f in str(cov.get("Features Covered", "")).split(",") if f.strip()]
        for f in features:
            if f not in feature_to_pdf_row:  # keep first occurrence
                feature_to_pdf_row[f] = idx

    # Build rows
    for idx, plan in enumerate(plan_data_list, start=1):
        feature_id = f"F{idx:03}"
        feature_name = plan.get("Feature", "")
        sub_feature  = plan.get("Sub Feature", "")

        # Remember starting lengths to decide if we added rows for this feature
        start_ports_len    = len(port_rows)
        start_tests_len    = len(testcase_rows)
        start_regcov_len   = len(register_rows)

        # ---- Ports ----
        for port in plan.get("Port Information", []) or []:
            port_rows.append({
                "Feature ID": feature_id,
                "Feature Name": feature_name,
                "Sub Feature": sub_feature,
                "Port Name": port.get("name", ""),
                "Direction": port.get("direction", ""),
                "Width": port.get("width", ""),
                "Description": port.get("description", ""),
                "Randomization": port.get("randomization", ""),
                "Constraints": port.get("constraints", ""),
                "Related Test Types": port.get("related_test_types", "")
            })

        # ---- Test Cases ----
        for tc in plan.get("Test Cases", []) or []:
            trace = tc.get("traceability", {}) or {}
            testcase_rows.append({
                "Feature ID": feature_id,
                "Feature Name": feature_name,
                "Sub Feature": sub_feature,
                "TestCaseName": tc.get("name", ""),
                "Scenario": tc.get("scenario", ""),
                "Traceability.TestName": trace.get("test_name", ""),
                "Traceability.SequenceName": trace.get("sequence_name", ""),
                "Traceability.AgentName": trace.get("agent_name", ""),
                "Traceability.CovergroupName": trace.get("covergroup_name", ""),
                "Inputs": tc.get("inputs", ""),
                "ExpectedOutputs": tc.get("expected_outputs", ""),
                "Steps": tc.get("steps", ""),
                "Constraints": tc.get("constraints", ""),
                "ScoreboardChecks": tc.get("scoreboard_checks", "")
            })

        # ---- Register Value Coverage ----
        regcovs = plan.get("Register Value Coverage", None)
        if regcovs is None:
            regcov_list = []
        elif isinstance(regcovs, dict):
            regcov_list = [regcovs]
        else:
            regcov_list = list(regcovs)  # assume iterable of dicts

        for regcov in regcov_list:
            # Header-ish row (keeps base fields together)
            register_rows.append({
                "Feature ID": feature_id,
                "Feature Name": feature_name,
                "Sub Feature": sub_feature,
                "Covergroups": regcov.get("covergroups", ""),
                "Valid Values": regcov.get("valid_values", ""),
                "Invalid Values": regcov.get("invalid_values", ""),
                "Bin Name": "",
                "Bin Values": "",
                "Bin Type": "",
                "Bin Description": "",
                "Cross Name": "",
                "Cross Description": ""
            })
            # Bins
            for b in regcov.get("bins", []) or []:
                register_rows.append({
                    "Feature ID": feature_id,
                    "Feature Name": feature_name,
                    "Sub Feature": sub_feature,
                    "Covergroups": regcov.get("covergroups", ""),
                    "Valid Values": regcov.get("valid_values", ""),
                    "Invalid Values": regcov.get("invalid_values", ""),
                    "Bin Name": b.get("bin_name", ""),
                    "Bin Values": b.get("values", ""),
                    "Bin Type": b.get("type", ""),
                    "Bin Description": b.get("description", ""),
                    "Cross Name": "",
                    "Cross Description": ""
                })
            # Cross coverage
            for cross in regcov.get("cross_coverage", []) or []:
                register_rows.append({
                    "Feature ID": feature_id,
                    "Feature Name": feature_name,
                    "Sub Feature": sub_feature,
                    "Covergroups": regcov.get("covergroups", ""),
                    "Valid Values": regcov.get("valid_values", ""),
                    "Invalid Values": regcov.get("invalid_values", ""),
                    "Bin Name": "",
                    "Bin Values": "",
                    "Bin Type": "",
                    "Bin Description": "",
                    "Cross Name": cross.get("cross_name", ""),
                    "Cross Description": cross.get("description", "")
                })

        # Build links only if we actually added rows for this feature
        link_ports  = f"#Port Information!A{start_ports_len + 2}"      if len(port_rows)     > start_ports_len  else ""
        link_tests  = f"#Test Cases!A{start_tests_len + 2}"            if len(testcase_rows) > start_tests_len  else ""
        link_regcov = f"#Register Value Coverage!A{start_regcov_len + 2}" if len(register_rows) > start_regcov_len else ""

        # Link to first matching row in PDF Coverage
        link_pdf = ""
        if feature_name in feature_to_pdf_row:
            link_pdf = f"#PDF Coverage!A{feature_to_pdf_row[feature_name]}"

        # ---- Verification plan (one row per feature) ----
        verification_plan_rows.append({
            "Feature ID": feature_id,
            "Feature Name": feature_name,
            "Sub Feature": sub_feature,  # << ADDED right after Feature Name
            "Spec Version": plan.get("Spec Version", ""),
            "Requirement Location": plan.get("Requirement Location", ""),
            "Description": plan.get("Description", ""),
            "Verification Goal": plan.get("Verification Goal", ""),
            "Test Type": plan.get("Test Type", ""),
            "Coverage Method": plan.get("Coverage Method", ""),
            "UVM Components Involved": plan.get("UVM Components Involved", ""),
            "Pass/Fail Criteria": plan.get("Pass/Fail Criteria", ""),
            "Sequences Coverage": plan.get("Sequences Coverage", ""),
            # Store links (not raw dicts) for Register Coverage
            "Link to Register Coverage": link_regcov,
            "Traceability": plan.get("Traceability", ""),
            "Test Case Coverage": plan.get("Test Case Coverage", ""),
            "Target Register and Justification": plan.get("Target Register and Justification", ""),
            "Link to Coverage": plan.get("Link to Coverage", ""),
            "Testcase Range": plan.get("Testcase Range", ""),
            "Testcase Design": plan.get("Testcase Design", ""),
            "Testcase Steps": plan.get("Testcase Steps", ""),
            "Testcase Inputs": plan.get("Testcase Inputs", ""),
            "Testcase Outputs": plan.get("Testcase Outputs", ""),
            "Constraints": plan.get("Constraints", ""),
            "Randomization Constraints and Rationale": plan.get("Randomization Constraints and Rationale", ""),
            "Sequence Implementation Notes": plan.get("Sequence Implementation Notes", ""),
            "Scoreboard and Checker": plan.get("Scoreboard and Checker", ""),
            "Link to Test Cases": link_tests,
            "Link to Ports": link_ports,
            "Link to PDF Coverage": link_pdf
        })

    # ---- DataFrames ----
    df_verification_plan = pd.DataFrame(verification_plan_rows)
    df_ports     = pd.DataFrame(port_rows)
    df_testcases = pd.DataFrame(testcase_rows)
    df_coverage  = pd.DataFrame(coverage_rows)
    df_registers = pd.DataFrame(register_rows)

    # ---- Write Excel ----
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        df_verification_plan.to_excel(writer, index=False, sheet_name="Verification Plan")
        df_ports.to_excel(writer, index=False, sheet_name="Port Information")
        df_testcases.to_excel(writer, index=False, sheet_name="Test Cases")
        df_coverage.to_excel(writer, index=False, sheet_name="PDF Coverage")
        df_registers.to_excel(writer, index=False, sheet_name="Register Value Coverage")

        wb = writer.book
        ws_plan = wb["Verification Plan"]

        # Build a column-name -> index map (1-based) to avoid hard-coded positions
        col_index = {name: i + 1 for i, name in enumerate(df_verification_plan.columns)}

        # Make the link cells clickable (and pretty)
        link_specs = [
            ("Link to Test Cases", "Go to Test Cases"),
            ("Link to Ports", "Go to Ports"),
            ("Link to Register Coverage", "Go to Register Coverage"),
            ("Link to PDF Coverage", "Go to PDF Coverage"),
        ]

        for r in range(2, len(df_verification_plan) + 2):
            row_dict = verification_plan_rows[r - 2]
            for col_name, label in link_specs:
                link_target = row_dict.get(col_name, "")
                if link_target:
                    c = col_index[col_name]
                    cell = ws_plan.cell(row=r, column=c)
                    cell.hyperlink = link_target
                    cell.value = label
                    cell.font = Font(color="0000FF", underline="single")

    print(f"✅ Multi-sheet verification plan with clickable links, register coverage, and PDF coverage saved to {output_file}")


def generate_verification_plan():
    print("Loading and chunking specification...")
    chunks, chunk_metadata = load_pdf_chunks(PDF_PATH)
    chunk_embeddings, embedder = embed_texts(chunks)

    print("Extracting features from specification using Gemini...")
    full_text = "\n".join(chunks)
    extracted_features = extract_features_from_spec(full_text)
    if not extracted_features:
        print("No features extracted")
        return

    with open(FEATURE_LIST_TXT, "w") as f:
        for feature in extracted_features:
            f.write(f"{feature}\n")

    validate_and_update_features(full_text, FEATURE_LIST_TXT)

    print("Loading feature list...")
    with open(FEATURE_LIST_TXT, "r") as f:
        features_clean = [line.strip() for line in f if line.strip()]

    print(f"Total features to process: {len(features_clean)}")

    chunk_usage = {}
    markdown_entries = []
    json_rows = []

    for feature in features_clean:
        print(f"Processing: {feature}")
        retrieved_chunks = retrieve_chunks_faiss(feature, chunk_embeddings, chunks, embedder)
        context = "\n\n".join([rc["text"] for rc in retrieved_chunks])

        for rc in retrieved_chunks:
            chunk_id = rc["chunk_id"]
            chunk_usage.setdefault(chunk_id, []).append(feature)

        result_json = ask_gemini_once(context, feature)
        if result_json:
            json_rows.append(result_json)
            markdown_entries.append(json_to_markdown(result_json))

    # Save TXT
    print("Saving to text file...")
    with open(OUTPUT_TXT, "w") as f:
        f.write("\n\n".join(markdown_entries))
        f.write("\n\n========================\n")
        f.write("📑 PDF Coverage Map\n")
        f.write("========================\n\n")
        for chunk_id, features in chunk_usage.items():
            f.write(f"[Chunk #{chunk_id}] Covered by: {', '.join(features)}\n")
            f.write(f"{chunks[chunk_id]}\n\n")

    # Save covered chunks with page & line info
    with open(COVERED_CHUNKS_TXT, "w") as f:
        f.write("📑 COVERED CHUNKS (Page & Line Numbers)\n")
        f.write("=====================================\n\n")
        for chunk_id, features in chunk_usage.items():
            meta = chunk_metadata[chunk_id]
            f.write(f"Chunk #{chunk_id} | Page {meta['page']} | Lines {meta['start_line']}-{meta['end_line']}\n")
            f.write(f"Features: {', '.join(features)}\n")
            f.write(f"Text: {chunks[chunk_id][:200]}...\n\n")  # preview first 200 chars

    # Save JSON
    with open(OUTPUT_JSON, "w") as f:
        json.dump(json_rows, f, indent=2)

    coverage_rows = [
        {"Chunk ID": chunk_id,
         "Page": chunk_metadata[chunk_id]['page'],
         "Lines": f"{chunk_metadata[chunk_id]['start_line']}-{chunk_metadata[chunk_id]['end_line']}",
         "Text": chunks[chunk_id],
         "Features Covered": ", ".join(features)}
        for chunk_id, features in chunk_usage.items()
    ]

    print("Saving to multi-sheet Excel...")
    export_verification_plan_multisheet(json_rows, coverage_rows, OUTPUT_multisheet_XLSX)
    print(f"Multi-sheet Excel saved to {OUTPUT_multisheet_XLSX}")

    print("Output files saved")


if __name__ == "__main__":
    generate_verification_plan()