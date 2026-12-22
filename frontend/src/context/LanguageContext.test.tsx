import { render, screen, cleanup } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it } from "vitest";
import { LanguageProvider, translateUiText, useLanguage, useUiText } from "./LanguageContext";

function Example() {
  const { setLanguage } = useLanguage();
  const uiText = useUiText();
  return <><h1>{uiText("Password")}</h1><button onClick={() => setLanguage("ar")}>Arabic</button></>;
}
afterEach(() => {
  cleanup();
  localStorage.removeItem("docflow.language.v1");
  document.documentElement.lang = "en";
  document.documentElement.dir = "ltr";
});
describe("Language preferences", () => {
  it("switches direction and restores saved language on remount", async () => {
    const result = render(<LanguageProvider><Example /></LanguageProvider>);
    expect(screen.getByRole("heading", { name: "Password" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Arabic" }));
    expect(document.documentElement.dir).toBe("rtl");
    expect(screen.getByRole("heading", { name: "كلمة المرور" })).toBeInTheDocument();
    result.unmount();
    render(<LanguageProvider><Example /></LanguageProvider>);
    expect(screen.getByRole("heading", { name: "كلمة المرور" })).toBeInTheDocument();
  });
  it("keeps unknown strings and English unchanged", () => {
    expect(translateUiText("INV-2026-123", "ar")).toBe("INV-2026-123");
    expect(translateUiText("Password", "en")).toBe("Password");
  });
});
