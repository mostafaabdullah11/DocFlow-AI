import type { ReactNode } from "react";

import {
  fireEvent,
  render,
  screen,
  waitFor,
} from "@testing-library/react";

import { MemoryRouter } from "react-router-dom";

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import { apiRequest } from "../services/api";

import BusinessExtendedPage from "./BusinessExtendedPage";

import NotificationBell from "../components/workspace/NotificationBell";


const auth = vi.hoisted(() => ({
  isAdmin: true,
  user: { id: "user-1" },
}));


vi.mock("../context/AuthContext", () => ({
  useAuth: () => auth,
}));


vi.mock(
  "../components/layout/AriesWorkspace",
  () => ({
    default: ({
      children,
    }: {
      children: ReactNode;
    }) => (
      <main>{children}</main>
    ),
  }),
);


vi.mock(
  "../services/api",
  async original =>
    Object.assign(
      {},
      await original<typeof import("../services/api")>(),
      {
        apiRequest: vi.fn(),
      },
    ),
);


const api = vi.mocked(apiRequest);


beforeEach(() => {
  auth.isAdmin = true;
  api.mockReset();
});


afterEach(() => {
  vi.restoreAllMocks();
});


function page(search: string) {

  return render(

    <MemoryRouter
      initialEntries={[
        `/operations/business/extended${search}`,
      ]}
    >

      <BusinessExtendedPage />

    </MemoryRouter>

  );
}


const empty = {
  items: [],
  total: 0,
  size: 10,

  counters: {
    validation_errors: 0,
    low_confidence: 0,
  },
};


describe("Advanced business workspace", () => {

  it(
    "hides financial views from employees even when URL requests one",

    async () => {

      auth.isAdmin = false;

      api.mockResolvedValue(empty);

      page("?view=orders");

      expect(
        await screen.findByText(
          "No matching documents.",
        ),
      ).toBeInTheDocument();

      expect(
        screen.queryByRole(
          "button",
          {
            name: "orders",
          },
        ),
      ).not.toBeInTheDocument();

      expect(
        screen.queryByRole(
          "button",
          {
            name: "matching",
          },
        ),
      ).not.toBeInTheDocument();

      expect(
        api.mock.calls.every(
          ([path]) =>
            path === "/operations/extended/documents",
        ),
      ).toBe(true);
    },
  );


  it(
    "passes the selected language to the backend",

    async () => {

      api.mockResolvedValue(empty);

      page("?view=documents");

      await screen.findByText(
        "No matching documents.",
      );

      fireEvent.change(

        screen.getByLabelText("language"),

        {
          target: {
            value: "AR",
          },
        },

      );

      await waitFor(() =>

        expect(api).toHaveBeenCalledWith(

          "/operations/extended/documents",

          expect.objectContaining({

            query: expect.objectContaining({
              language: "AR",
            }),

          }),

        ),

      );
    },
  );


  it(
    "opens the notification drawer and provides a read action",

    async () => {

      vi.spyOn(
        document,
        "hidden",
        "get",
      ).mockReturnValue(false);

      api.mockImplementation(

        path => Promise.resolve(

          path.endsWith("unread-count")

            ? {
                unread: 1,
              }

            : path.endsWith("/read")

              ? {
                  updated: 1,
                }

              : {
                  unread: 1,

                  items: [
                    {
                      id: "note-1",

                      title: "Review required",

                      code: "N4",

                      read: false,

                      document_id: null,

                      at: "2026-12-09",
                    },
                  ],
                },

        ),

      );

      render(

        <MemoryRouter>

          <NotificationBell />

        </MemoryRouter>,

      );

      fireEvent.click(

        await screen.findByRole(
          "button",
          {
            name: "Notifications, 1 unread",
          },
        ),

      );

      expect(
        await screen.findByText(
          "Review required",
        ),
      ).toBeInTheDocument();

      fireEvent.click(

        screen.getByRole(
          "button",
          {
            name: "Mark read",
          },
        ),

      );

      await waitFor(() =>

        expect(api).toHaveBeenCalledWith(

          "/operations/notifications/note-1/read",

          expect.objectContaining({
            method: "POST",
          }),

        ),

      );
    },
  );

});