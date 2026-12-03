import { useEffect, useMemo } from "react";

import adminDocument from "./legacy/admin.html?raw";
import chatDocument from "./legacy/chat.html?raw";

function bodyMarkup(documentText) {
  const match = documentText.match(/<body[^>]*>([\s\S]*?)<\/body>/i);
  return (match?.[1] || "").replace(/<script[\s\S]*?<\/script>/gi, "");
}

function LegacyReactPage({ kind }) {
  const isAdmin = kind === "admin";
  const markup = useMemo(
    () => bodyMarkup(isAdmin ? adminDocument : chatDocument),
    [isAdmin],
  );

  useEffect(() => {
    document.body.className = isAdmin ? "" : "auth-pending";
    document.title = isAdmin ? "Quản trị · FPT Assist" : "FPT Assist";
    if (isAdmin) {
      void import("./legacy/admin.js");
    } else {
      void import("./legacy/chat.js");
    }

    return () => {
      document.body.className = "";
    };
  }, [isAdmin]);

  useEffect(() => {
    if (isAdmin) {
      void import("./legacy/admin.css");
    } else {
      void import("./legacy/styles.css");
    }
  }, [isAdmin]);

  return <div dangerouslySetInnerHTML={{ __html: markup }} />;
}

export function App() {
  const page = window.location.pathname.startsWith("/admin") ? "admin" : "chat";
  return <LegacyReactPage kind={page} />;
}
