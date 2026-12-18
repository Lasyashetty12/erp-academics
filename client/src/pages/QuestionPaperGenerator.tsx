// The Question Paper Generator tile. The module itself lives in features/qpaper and is used as it is: it brings its
// own router, screens and styles. The ERP shows it inside the dashboard with an in-memory router (the ERP's own
// screens are tabs, not URLs), and serves only its print page at a real URL (see main.tsx), because the module
// opens that page in a new browser tab and the PDF worker loads it by address.
import React from 'react';
import { ArrowLeft } from 'lucide-react';
import { BrowserRouter, MemoryRouter, Route, Routes } from 'react-router-dom';
import { QPaperRoutes } from '../features/qpaper';
import '../features/qpaper/erpConfig';

export const QuestionPaperGenerator: React.FC<{ onBack: () => void }> = ({ onBack }) => (
  <div className="mx-auto max-w-6xl space-y-5">
    <div className="flex items-center gap-4">
      <button
        onClick={onBack}
        className="press flex h-11 w-11 items-center justify-center rounded-full border border-[#ded9cf] bg-white text-slate-700 shadow-sm transition hover:border-[#a3161b]/40"
        title="Back to Dashboard"
        aria-label="Back to Dashboard"
      >
        <ArrowLeft className="h-4 w-4" />
      </button>
      <div>
        <h1 className="font-heading text-xl font-bold text-slate-900">Question Paper Generator</h1>
        <p className="text-xs text-slate-500">Manchester PU College • Build NEET, JEE and assignment papers</p>
      </div>
    </div>
    <MemoryRouter initialEntries={['/question-papers']}>
      <Routes>
        <Route path="/question-papers/*" element={<QPaperRoutes />} />
      </Routes>
    </MemoryRouter>
  </div>
);

/** The module's print page at its real address (/question-papers/print/<id>), outside the dashboard. */
export const QuestionPaperPrintPage: React.FC = () => (
  <BrowserRouter>
    <Routes>
      <Route path="/question-papers/*" element={<QPaperRoutes />} />
    </Routes>
  </BrowserRouter>
);

export default QuestionPaperGenerator;
