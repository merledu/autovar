import sys
import fitz
import google.generativeai as genai
from sentence_transformers import SentenceTransformer
import faiss
import re
import json
import pandas as pd

# CONFIGURATION
GEMINI_API_KEY = "AIzaSyDDsCVEbLTGlAhULhCD9vQrDIuJj7Gn3m8"
genai.configure(api_key=GEMINI_API_KEY)

PDF_PATH = sys.argv[1]
OUTPUT_TXT = "Rag\NewOutputs\MiniUart_verifcationplan.txt"
OUTPUT_XLSX = "Rag\NewOutputs\MiniUart_verifcationplan.xlsx"
OUTPUT_JSON = "Rag\NewOutputs\MiniUart_verifcationplan.json"
FEATURE_LIST_TXT = "Rag\NewOutputs\MiniUart_extracted_features.txt"

MODEL_NAME = "all-MiniLM-L6-v2"

#PDF CHUNKING
def load_pdf_chunks(path, chunk_size=500):
    """Load the PDF and split text into chunks."""
    doc = fitz.open(path)
    text = "".join([page.get_text() for page in doc])
    return text, [text[i:i+chunk_size] for i in range(0, len(text), chunk_size)]

#EMBEDDING
def embed_texts(texts):
    model = SentenceTransformer(MODEL_NAME)
    embeddings = model.encode(texts, convert_to_numpy=True, normalize_embeddings=True)
    return embeddings, model

#FAISS RETRIEVAL
def retrieve_chunks_faiss(query, chunk_embeddings, chunks, embedder, top_k=5):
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

#FEATURE EXTRACTION
def extract_features_from_spec(full_text):
    prompt = f"""
You are a hardware verification expert.
From the following UART specification document text, extract **all distinct features** that should be verified in a UVM-based testbench.
Return them as a **Python list of strings**, one string per feature.
Avoid duplicates and ensure completeness.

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

Now, carefully **review the full specification text** below and determine:
1. If any **important features are missing** from the extracted list.
2. If yes, provide a list of **only the missing features** that should be verified in a UVM testbench.

Return your response as a **Python list of strings** (one per missing feature). If nothing is missing, return an empty list [].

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

#NEW SINGLE GEMINI CALL
def ask_gemini_once(context, query):
    """Ask Gemini once for JSON structured verification plan entry."""
    prompt = f"""
You are an expert UVM engineer verifying a UART IP block.

Based on the following UART specification:

{context}

Please generate a single verification plan entry for the feature: "{query}".

Use this exact JSON format:
{{
"Feature": "<feature name>",
"Sub Feature": "<if applicable>",
"Description": "<brief technical description of the feature>",  
"Verification Goal": "<what to verify>",
"UVM Components Involved": "<UVM components>",  
"Pass/Fail Criteria": "<expected behavior>", 
"Test Type": "<directed, constrained random, assertion-based, etc.>",  
"Coverage Method": "<functional, code, assertion, covergroups, coverpoints, etc.>",  
"Link to Coverage": "<coverage report or tag>",  
"Target Register and Justification": "<register(s) to configure or observe>",  
"Testcase Range": {{
    "min": "<minimal case>",
    "mid": "<nominal case>",
    "max": "<stress case>"
  }}, 
"Testcase Design": "<how to design the test>", 
"Testcase Steps": "<step-by-step instructions>",
"Testcase Inputs": "<input values>",
"Testcase Outputs": "<expected outputs>",
"Randomization Constraints and Rationale": "<constraints or value ranges>",
"Sequence Implementation Notes": "<how UVM sequences will target this feature>"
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

# JSON TO MARKDOWN
def json_to_markdown(entry):
    return f"""### Feature: {entry['Feature']}
**Sub Feature:** {entry.get('Sub Feature', '')}  
**Description:** {entry.get('Description', '')}  
**Verification Goal:** {entry.get('Verification Goal', '')}  
**UVM Components Involved:** {entry.get('UVM Components Involved', '')}  
**Pass/Fail Criteria:** {entry.get('Pass/Fail Criteria', '')}  
**Test Type:** {entry.get('Test Type', '')}  
**Coverage Method:** {entry.get('Coverage Method', '')}  
**Link to Coverage:** {entry.get('Link to Coverage', '')}  
**Target Register and Justification:** {entry.get('Target Register and Justification', '')}  
**Test Case Range (Min / Mid / Max):** {entry['Testcase Range']['min']} / {entry['Testcase Range']['mid']} / {entry['Testcase Range']['max']}
**Testcase Design:** {entry.get('Testcase Design', '')}  
**Testcase Steps:** {entry.get('Testcase Steps', '')}  
**Testcase Inputs:** {entry.get('Testcase Inputs', '')}  
**Testcase Outputs:** {entry.get('Testcase Outputs', '')}  
**Randomization Constraints and Rationale:** {entry.get('Randomization Constraints and Rationale', '')}  
**Sequence Implementation Notes:** {entry.get('Sequence Implementation Notes', '')}  
"""

def generate_verification_plan():
    print("Loading and chunking specification...")
    full_text, chunks = load_pdf_chunks(PDF_PATH)
    chunk_embeddings, embedder = embed_texts(chunks)

    print("Extracting features from specification using Gemini...")
    extracted_features = extract_features_from_spec(full_text)
    if not extracted_features:
        print("No features extracted")
        return

    # Save features to a file
    with open(FEATURE_LIST_TXT, "w") as f:
        for feature in extracted_features:
            f.write(f"{feature}\n")

    # Validate & update features
    validate_and_update_features(full_text, FEATURE_LIST_TXT)

    print("Loading feature list...")
    with open(FEATURE_LIST_TXT, "r") as f:
        features_clean = [line.strip() for line in f if line.strip()]

    print(f"Total features to process: {len(features_clean)}")

    chunk_usage = {}
    markdown_entries = []
    json_rows = []

    # Process each feature
    for feature in features_clean:
        print(f"Processing: {feature}")
        retrieved_chunks = retrieve_chunks_faiss(feature, chunk_embeddings, chunks, embedder)

        # Combine context for Gemini
        context = "\n\n".join([rc["text"] for rc in retrieved_chunks])

        # Track chunks used
        for rc in retrieved_chunks:
            chunk_id = rc["chunk_id"]
            chunk_usage.setdefault(chunk_id, []).append(feature)

        # Ask Gemini once
        result_json = ask_gemini_once(context, feature)
        if result_json:
            json_rows.append(result_json)
            markdown_entries.append(json_to_markdown(result_json))

    # Save TXT (Markdown-style)
    print("Saving to text file...")
    with open(OUTPUT_TXT, "w") as f:
        f.write("\n\n".join(markdown_entries))
        f.write("\n\n========================\n")
        f.write("📑 PDF Coverage Map\n")
        f.write("========================\n\n")
        for chunk_id, features in chunk_usage.items():
            f.write(f"[Chunk #{chunk_id}] Covered by: {', '.join(features)}\n")
            f.write(f"{chunks[chunk_id]}\n\n")

    # save JSON
    with open(OUTPUT_JSON, "w") as f:
        json.dump(json_rows, f, indent=2)

    # Save Excel 
    print("Saving to Excel...")
    df = pd.DataFrame(json_rows)
    coverage_rows = [
        {"Chunk ID": chunk_id, "Text": chunks[chunk_id], "Features Covered": ", ".join(features)}
        for chunk_id, features in chunk_usage.items()
    ]
    coverage_df = pd.DataFrame(coverage_rows)

    with pd.ExcelWriter(OUTPUT_XLSX) as writer:
        df.to_excel(writer, sheet_name="Verification Plan", index=False)
        coverage_df.to_excel(writer, sheet_name="PDF Coverage", index=False)

    print(f"✅ Done: ✅ Output files saved")

    # Highlight PDF 
    print("Highlighting PDF...")
    highlighted_pdf_path = "/home/kinzaa/UVMverifier/NewOutputs/highlighted_pdf.pdf"

    doc = fitz.open(PDF_PATH)
    for chunk_id, features in chunk_usage.items():
        text_to_highlight = chunks[chunk_id]
        for page in doc:
            areas = page.search_for(text_to_highlight)
            for area in areas:
                highlight = page.add_highlight_annot(area)
                highlight.set_info(info={"title": "UVM RAG Coverage",
                                         "subject": ", ".join(features)})
                highlight.update()

    doc.save(highlighted_pdf_path, garbage=4, deflate=True)
    doc.close()
    print(f"✅ Highlighted PDF saved")

if __name__ == "__main__":
    generate_verification_plan()