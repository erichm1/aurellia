import { createRoot } from "react-dom/client";
import { App } from "./ui/App";
import { fineIcons } from "./ui/icons";
import "./ui/styles.css";

fineIcons();
createRoot(document.getElementById("root")!).render(<App />);
