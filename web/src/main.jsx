import { useSyncExternalStore } from "react";
import { createRoot } from "react-dom/client";
import "@fontsource/inter/latin-400.css";
import "@fontsource/inter/latin-500.css";
import "@fontsource/inter/latin-600.css";
import "./index.css";
import { Toaster } from "@/components/ui/sonner";
import { TooltipProvider } from "@/components/ui/tooltip";
import { AskProvider } from "./ui.jsx";
import App, { Logo } from "./App.jsx";
import { LinkPage, fromLink } from "./SignIn.jsx";
import { applyTheme, getTheme } from "./lib.js";

applyTheme(getTheme());
const onTheme = (f) => { addEventListener("jobrat-theme", f); return () => removeEventListener("jobrat-theme", f); };
const Messages = () => <Toaster theme={useSyncExternalStore(onTheme, getTheme).toLowerCase()} position="bottom-right" />;
const Root = () => (
  <TooltipProvider>
    <AskProvider>
      {fromLink ? <LinkPage logo={<Logo />} /> : <App />}
    </AskProvider>
    <Messages />
  </TooltipProvider>
);

createRoot(document.getElementById("root")).render(<Root />);
