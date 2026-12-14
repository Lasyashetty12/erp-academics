// The Excel writer is fetched only when an answer key is exported, so Questions and Tests open without it.
const CDN = "https://cdnjs.cloudflare.com/ajax/libs/";
let excel = null;
export const need = {
  excel: () => (excel ||= new Promise((ok, fail) => {
    if (window.ExcelJS) return ok();
    const s = document.createElement("script");
    s.src = CDN + "exceljs/4.4.0/exceljs.min.js"; s.onload = ok;
    s.onerror = () => { excel = null; fail(new Error("Could not load the Excel writer")); };
    document.head.appendChild(s);
  })),
};
