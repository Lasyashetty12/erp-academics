import { qpConfig } from "../config";

/** Links inside the module, under the base path where <QPaperRoutes/> is mounted. */
export const paths = {
  home: () => `${qpConfig().basePath}`,
  newPaper: (step = 1) => `${qpConfig().basePath}/new${step > 1 ? `/${step}` : ""}`,
  paper: (id: string) => `${qpConfig().basePath}/paper/${id}`,
  subject: (id: string, si: number) => `${qpConfig().basePath}/paper/${id}/subject/${si}`,
  print: (id: string, view = "paper") => `${qpConfig().basePath}/print/${id}?view=${view}`,
  questions: () => `${qpConfig().basePath}/questions`,
  newQuestion: () => `${qpConfig().basePath}/questions/new`,
  editQuestion: (id: string) => `${qpConfig().basePath}/questions/${id}`,
  grand: () => `${qpConfig().basePath}/grand`,
  grandYear: (exam: string, year: string) => `${qpConfig().basePath}/grand/y/${encodeURIComponent(exam)}/${encodeURIComponent(year)}`,
  grandTests: () => `${qpConfig().basePath}/grand-tests`,
  grandPaper: (n: number) => `${qpConfig().basePath}/grand/${n}`,
};
