// Points the question paper module at the ERP's API. Imported by every ERP screen that uses the module's API.
import { configureQPaper } from "./config";

// The module wants the API's address without "/api" ("" = same site, which is how the Vercel and Vite proxies work).
configureQPaper({
  apiUrl: (import.meta.env.VITE_API_URL ?? "").replace(/\/api\/?$/, ""),
  basePath: "/question-papers",
});
