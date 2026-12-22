import { useEffect, useState } from "react";
import { createRoot } from "react-dom/client";
import { StringSense } from "@/components/string-sense";
import type { Locale } from "@/i18n";
import "@/app/globals.css";

// Footer language links point at /en, /es and /ja on the site. Here they switch in place.
function App() {
  const [locale, setLocale] = useState<Locale>("en");
  useEffect(() => {
    const onClick = (event: MouseEvent) => {
      const link = (event.target as Element).closest?.("a[hreflang]");
      const next = link?.getAttribute("href")?.match(/^\/(en|es|ja)$/)?.[1];
      if (!next) return;
      event.preventDefault();
      setLocale(next as Locale);
      window.scrollTo(0, 0);
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, []);
  return <StringSense key={locale} initialLocale={locale} />;
}

createRoot(document.getElementById("root")!).render(<App />);
