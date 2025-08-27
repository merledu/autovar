

// src/renderer/partials/review-plan.js

export default async function() {
  const filePath = 'Rag/NewOutputs/MiniUart_verifcationplan.xlsx';

   const buf = await window.electronAPI.readFile('Rag/NewOutputs/MiniUart_verifcationplan.xlsx');

  // 2. Parse with SheetJS (XLSX is global from CDN)
  const workbook = XLSX.read(buf, { type: 'array' ,dense : true});

  const sheetTabsDiv = document.getElementById('sheetTabs');
  const sheetContainer = document.getElementById('sheetContainer');

  sheetTabsDiv.innerHTML = '';
  sheetContainer.innerHTML = '';

  console.log(`Loaded workbook with ${workbook.SheetNames.length} sheets.`);

  workbook.SheetNames.forEach((sheetName, index) => {
    const tab = document.createElement('button');
    tab.innerText = sheetName;
    tab.style.marginRight = '8px';
    tab.onclick = () => {
      const sheet = workbook.Sheets[sheetName];
      const htmlString = XLSX.utils.sheet_to_html(sheet);
      sheetContainer.innerHTML = htmlString;
    };
    sheetTabsDiv.appendChild(tab);

    if (index === 0) {
      const sheet = workbook.Sheets[sheetName];
      sheetContainer.innerHTML = XLSX.utils.sheet_to_html(sheet);
    }
  });
}

// document.getElementById('downloadVerificationPlanBtn').addEventListener('click', async () => {
//   console.log('Verification plan loaded successfully.');
//   try {
//     // Replace this with the actual backend endpoint
//     loadExcel('Rag/NewOutputs/MiniUart_verifcationplan.xlsx');
    
//   } catch (err) {
//     alert('Failed to download file. Please try again later.');
//     console.error(err);
//   }
// });
