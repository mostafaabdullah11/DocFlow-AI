
import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";

import { MemoryRouter } from "react-router-dom";

import {
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import { apiRequest } from "../../services/api";

import LiveNotificationBell from "./LiveNotificationBell";

vi.mock("../../services/api", () => ({
  apiRequest: vi.fn(),

  getSessionVersion: () => 1,
}));

vi.mock("../../services/workspaceService", () => ({
  errorMessage: (error: unknown) =>
    error instanceof Error
      ? error.message
      : String(error),
}));

const api = vi.mocked(apiRequest);

const note = {
  id: "note-1",
  code: "N4",
  title: "Review required",
  body: "Invoice needs review",
  document_id: "doc/1",
  at: "2026-12-11",
  read: false,
};

function setup(platform = false) {
  return render(
    <MemoryRouter>
      <LiveNotificationBell platform={platform} />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  vi.spyOn(
    document,
    "hidden",
    "get",
  ).mockReturnValue(false);

  api.mockReset();

  let read = false;

  api.mockImplementation(
    async (path, options) => {
      if (
        path === "/notifications" &&
        options?.method !== "POST"
      ) {
        return {
          items: [
            {
              ...note,
              read,
            },
          ],
          unread: read ? 0 : 1,
        };
      }

      if (
        path === "/notifications/unread-count"
      ) {
        return {
          unread: read ? 0 : 1,
        };
      }

      if (
        path === "/notifications/note-1/read" ||
        path === "/notifications/read-all"
      ) {
        read = true;

        return {
          ok: true,
        };
      }

      throw new Error(
        `Unexpected request: ${path}`,
      );
    },
  );
});

async function open() {
  fireEvent.click(
    await screen.findByRole(
      "button",
      {
        name: "Notifications, 1 unread",
      },
    ),
  );

  await screen.findByText(
    "Review required",
  );
}

describe("live notification bell", () => {
  it("renders platform security activity and persists its read state using platform endpoints", async () => {
    let read = false;
    api.mockImplementation(async (path) => {
      if (path === "/platform/notifications") return {
        items: [{ ...note, code: "SECURITY", title: "platform.auth.login", document_id: null, read }],
        unread: read ? 0 : 1,
      };
      if (path === "/platform/notifications/note-1/read") { read = true; return undefined; }
      throw new Error("Unexpected endpoint");
    });
    setup(true);
    fireEvent.click(await screen.findByRole("button", { name: "Notifications, 1 unread" }));
    const label = await screen.findByText("Platform sign-in");
    expect(label.closest("article")).toHaveAttribute("data-read", "false");
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/platform/audit");
    expect(label.closest("article")?.querySelector("time")).toHaveAttribute("title");
    fireEvent.click(screen.getByRole("button", { name: "Mark read" }));
    await waitFor(() => expect(screen.getByText("Platform sign-in").closest("article")).toHaveAttribute("data-read", "true"));
    expect(api).toHaveBeenCalledWith("/platform/notifications/note-1/read", expect.objectContaining({ method: "POST" }));
  });
  it(
    "uses real endpoints and valid live routes, not fixture Copilot",

    async () => {
      setup();

      await open();

      expect(api).toHaveBeenCalledWith(
        "/notifications",

        expect.objectContaining({
          requiresAuth: true,
          cache: "no-store",

          query: {
            page: 1,
            size: 10,
          },
        }),
      );

      expect(api).toHaveBeenCalledWith(
        "/notifications/unread-count",

        expect.objectContaining({
          requiresAuth: true,
        }),
      );

      expect(
        screen.getByRole("link", {
          name: "Open",
        }),
      ).toHaveAttribute(
        "href",
        "/documents/doc%2F1",
      );

      expect(
        screen.getByRole("link", {
          name: "View all notifications",
        }),
      ).toHaveAttribute(
        "href",
        "/operations/business?tab=notifications",
      );

      expect(
        screen.queryByRole("button", {
          name: "Copilot",
        }),
      ).not.toBeInTheDocument();
    },
  );

  it.each([
    [
      "Mark read",
      "/notifications/note-1/read",
    ],
    [
      "Mark all read",
      "/notifications/read-all",
    ],
  ])(
    "%s refreshes the unread count",

    async (label, path) => {
      setup();

      await open();

      fireEvent.click(
        screen.getByRole("button", {
          name: label,
        }),
      );

      await waitFor(() =>
        expect(api).toHaveBeenCalledWith(
          path,

          expect.objectContaining({
            method: "POST",
            requiresAuth: true,
          }),
        ),
      );

      expect(
        await screen.findByRole("button", {
          name: "Notifications, 0 unread",
        }),
      ).toBeInTheDocument();

      expect(screen.getByText("Review required").closest("article")).toHaveAttribute("data-read", "true");
      expect(screen.queryByRole("button", { name: "Mark read" })).not.toBeInTheDocument();
    },
  );

  it(
    "pauses polling in a hidden tab and resumes on visibility change",

    async () => {
      const hidden = vi.spyOn(
        document,
        "hidden",
        "get",
      ).mockReturnValue(true);

      setup();

      expect(api).not.toHaveBeenCalled();

      hidden.mockReturnValue(false);

      fireEvent(
        document,
        new Event("visibilitychange"),
      );

      expect(
        await screen.findByRole("button", {
          name: "Notifications, 1 unread",
        }),
      ).toBeInTheDocument();
    },
  );

  it(
    "reports network errors instead of showing a false zero count",

    async () => {
      api.mockRejectedValue(
        new Error("Network unavailable"),
      );

      setup();

      fireEvent.click(
        screen.getByRole("button", {
          name: "Notifications, count unavailable",
        }),
      );

      expect(
        await screen.findByRole("alert"),
      ).toHaveTextContent(
        "Network unavailable",
      );

      expect(
        screen.queryByText("No notifications."),
      ).not.toBeInTheDocument();
    },
  );

  it(
    "closes with Escape and returns focus to the trigger",

    async () => {
      setup();

      await open();

      expect(
        screen.getByRole("button", {
          name: "Close panel",
        }),
      ).toHaveFocus();

      fireEvent.keyDown(
        document,
        {
          key: "Escape",
        },
      );

      expect(
        screen.queryByRole("dialog"),
      ).not.toBeInTheDocument();

      expect(
        screen.getByRole("button", {
          name: "Notifications, 1 unread",
        }),
      ).toHaveFocus();
    },
  );
});
