import type { ReactNode } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { apiRequest } from "../services/api";
import BusinessWorkspacePage from "./BusinessWorkspacePage";

const auth = vi.hoisted(() => ({
  isAdmin: true,
  user: { id: "user-1" },
}));

vi.mock("../context/AuthContext", () => ({
  useAuth: () => auth,
}));

vi.mock("../components/layout/AriesWorkspace", () => ({
  default: ({ children }: { children: ReactNode }) => (
    <main>{children}</main>
  ),
}));

vi.mock("../services/api", async (original) => ({
  ...await original<typeof import("../services/api")>(),
  apiRequest: vi.fn(),
}));

const api = vi.mocked(apiRequest);

function show(search: string) {
  return render(
    <MemoryRouter initialEntries={[`/operations/business${search}`]}>
      <BusinessWorkspacePage />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  auth.isAdmin = true;
  api.mockReset();
});

describe("Business workspace", () => {
  it("hides financial administration from employees", async () => {
    auth.isAdmin = false;

    api.mockResolvedValue({
      items: [],
      counters: {},
      total: 0,
      size: 10,
    });

    show("?tab=reports");

    expect(
      await screen.findByText("No documents match these filters."),
    ).toBeInTheDocument();

    expect(
      screen.queryByRole("button", { name: "reports" }),
    ).not.toBeInTheDocument();

    expect(
      screen.queryByRole("button", { name: "fixtures" }),
    ).not.toBeInTheDocument();
  });

  it("keeps N9 mandatory and writes notification preferences", async () => {
    api.mockImplementation(path =>
      Promise.resolve(
        path.endsWith("notification-preferences")
          ? {
              disabled: [],
              mandatory: ["N9"],
            }
          : {
              items: [],
              unread: 0,
              total: 0,
            },
      ),
    );

    show("?tab=notifications");

    expect(
      await screen.findByLabelText("N9 — mandatory security"),
    ).toBeDisabled();

    fireEvent.click(screen.getByLabelText("N3"));

    fireEvent.click(
      screen.getByRole("button", { name: "Save preferences" }),
    );

    await waitFor(() =>
      expect(api).toHaveBeenCalledWith(
        "/operations/notification-preferences",
        expect.objectContaining({
          method: "PUT",
          body: {
            disabled: ["N3"],
          },
        }),
      ),
    );
  });

  it("renders Arabic read-only answer and clears session history", async () => {
    api.mockImplementation(path =>
      Promise.resolve(
        path.endsWith("suggestions")
          ? []
          : {
              intent: "UNSUPPORTED",
              language: "ar",
              answer_text: "لا يمكنني تنفيذ ذلك",
              source: "NONE",
              explanation: "Read only",
              data: [],
              citations: [],
              suggestions: [],
              chart_spec: null,
            },
      ),
    );

    show("?tab=copilot");

    fireEvent.change(
      screen.getByLabelText("Question"),
      {
        target: {
          value: "اعتمد الفاتورة",
        },
      },
    );

    fireEvent.click(
      screen.getByRole("button", { name: "Ask" }),
    );

    expect(
      await screen.findByText("لا يمكنني تنفيذ ذلك"),
    ).toBeInTheDocument();

    fireEvent.click(
      screen.getByRole("button", { name: "Clear session history" }),
    );

    expect(
      screen.queryByText("لا يمكنني تنفيذ ذلك"),
    ).not.toBeInTheDocument();
  });
});