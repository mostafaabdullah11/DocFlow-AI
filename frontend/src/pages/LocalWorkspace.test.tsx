import type {
  ReactNode,
} from "react";

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import {
  cleanup,
  fireEvent,
  render,
  screen,
  within,
} from "@testing-library/react";

import { MemoryRouter } from "react-router-dom";

import LocalDashboardPage from "./LocalDashboardPage";
import LocalUploadPage from "./LocalUploadPage";

import {
  workspaceApi,
} from "../services/workspaceService";


vi.mock(
  "../context/AuthContext",
  () => ({
    useAuth: () => ({
      user: {
        full_name: "Test Admin",
        is_active: true,
        permissions: ["exports:create"],
      },
      isAdmin: true,
    }),
  }),
);


vi.mock(
  "../components/layout/AriesWorkspace",
  () => ({
    EnterpriseIcon: () => (
      <svg aria-hidden="true" />
    ),

    default: ({
      children,
      action,
    }: {
      children: ReactNode;
      action?: ReactNode;
    }) => (
      <main>
        {action}
        {children}
      </main>
    ),
  }),
);


afterEach(() => {

  cleanup();

  vi.restoreAllMocks();

});


describe("Local dashboard", () => {

  it(
    "renders statistics returned by the backend",
    async () => {

      vi.spyOn(
        workspaceApi,
        "dashboard",
      ).mockResolvedValue({
        uploaded: 3,
        processed: 3,
        awaiting_review: 2,
        approved: 1,
        potential_duplicates: 1,
        with_warnings: 1,
      });

      render(
        <MemoryRouter>
          <LocalDashboardPage />
        </MemoryRouter>
      );

      const card = await screen.findByRole(
        "link",
        {
          name: /Total uploaded/i,
        },
      );

      expect(
        within(card).getByText("3"),
      ).toBeTruthy();

      expect(
        screen.getByRole(
          "link",
          {
            name: /Potential duplicates/i,
          },
        ).getAttribute("href"),
      ).toBe(
        "/documents?bucket=duplicates",
      );

    },
  );


  it(
    "renders an error when dashboard loading fails",
    async () => {

      vi.spyOn(
        workspaceApi,
        "dashboard",
      ).mockRejectedValue(
        new Error("Backend unavailable."),
      );

      render(
        <MemoryRouter>
          <LocalDashboardPage />
        </MemoryRouter>
      );

      const alert = await screen.findByRole(
        "alert",
      );

      expect(alert.textContent).toContain(
        "Backend unavailable.",
      );

    },
  );

});


describe("Local document upload", () => {

  beforeEach(() => {

    vi.spyOn(
      workspaceApi,
      "list",
    ).mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 10,
    });

  });


  it(
    "rejects unsupported files before upload",
    () => {

      const upload = vi.spyOn(
        workspaceApi,
        "upload",
      );

      render(
        <MemoryRouter>
          <LocalUploadPage />
        </MemoryRouter>
      );

      const file = new File(
        ["invalid document"],
        "document.txt",
        {
          type: "text/plain",
        },
      );

      fireEvent.change(
        screen.getByLabelText(
          "Choose document",
        ),
        {
          target: {
            files: [file],
          },
        },
      );

      expect(
        screen.getByRole("alert").textContent,
      ).toContain(
        "Choose a PDF",
      );

      expect(upload).not.toHaveBeenCalled();

    },
  );


  it(
    "uploads a supported file and displays the result",
    async () => {

      const upload = vi.spyOn(
        workspaceApi,
        "upload",
      ).mockResolvedValue({
        document_id: "test-document-id",
        company_id: "test-company-id",
        uploaded_by: "test-user-id",

        document_type: "INVOICE",
        status: "UPLOADED",

        file_name: "invoice.pdf",
        content_type: "application/pdf",
        file_size: 10,
        page_count: 1,

        created_at: "2026-11-29T12:00:00Z",
        updated_at: "2026-11-29T12:00:00Z",

        extraction: null,
        is_fixture: false,
      });

      render(
        <MemoryRouter>
          <LocalUploadPage />
        </MemoryRouter>
      );

      const file = new File(
        ["%PDF-test"],
        "invoice.pdf",
        {
          type: "application/pdf",
        },
      );

      fireEvent.change(
        screen.getByLabelText(
          "Choose document",
        ),
        {
          target: {
            files: [file],
          },
        },
      );

      fireEvent.click(
        screen.getByRole(
          "button",
          {
            name: "Upload document",
          },
        ),
      );

      expect(
        await screen.findByText(
          "Document uploaded successfully.",
        ),
      ).toBeTruthy();

      expect(upload).toHaveBeenCalledWith(
        file,
        "INVOICE",
      );

    },
  );

});