
import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

import {
  afterEach,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import { apiRequest } from "../../services/api";
import LiveDocumentActivity from "./LiveDocumentActivity";


vi.mock("../../context/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "current-user",
      company_id: "company-1",
      role: "EMPLOYEE",
      is_active: true,
    },
  }),
}));


vi.mock(
  "../../services/api",
  async importOriginal => ({
    ...await importOriginal<
      typeof import("../../services/api")
    >(),

    apiRequest: vi.fn(),
  }),
);


const api = vi.mocked(apiRequest);

const documentId = "doc/100";
const base = "/documents/doc%2F100";


const ownComment = {
  id: "comment/1",
  author_id: "current-user",
  body: "My original comment",
  created_at: "2026-12-01T10:00:00Z",
  edited_at: null as string | null,
};


const otherComment = {
  id: "comment-2",
  author_id: "another-user",
  body: "Another user's comment",
  created_at: "2026-12-01T11:00:00Z",
  edited_at: null as string | null,
};


const activity = {
  id: "event-1",
  kind: "WORKFLOW",
  actor_id: null,
  action: "Document processed",
  at: "2026-12-01T12:00:00Z",
};


beforeEach(() => {
  api.mockReset();

  vi.spyOn(
    window,
    "confirm",
  ).mockReturnValue(true);

  let comments = [
    { ...ownComment },
    { ...otherComment },
  ];

  api.mockImplementation(
    async (path, options) => {

      if (
        path === `${base}/comments` &&
        options?.method !== "POST"
      ) {
        return {
          items: comments,
          total: comments.length,
        };
      }

      if (path === `${base}/timeline`) {
        return {
          items: [activity],
          total: 1,
        };
      }

      if (
        path === `${base}/comments` &&
        options?.method === "POST"
      ) {
        const body = options.body as {
          body: string;
        };

        comments = [
          {
            ...ownComment,
            id: "comment-new",
            body: body.body,
          },
          ...comments,
        ];

        return { ok: true };
      }

      if (
        path === "/comments/comment%2F1" &&
        options?.method === "PATCH"
      ) {
        const body = options.body as {
          body: string;
        };

        comments = comments.map(comment =>
          comment.id === ownComment.id
            ? {
                ...comment,
                body: body.body,
                edited_at:
                  "2026-12-01T13:00:00Z",
              }
            : comment,
        );

        return { ok: true };
      }

      if (
        path === "/comments/comment%2F1" &&
        options?.method === "DELETE"
      ) {
        comments = comments.filter(
          comment =>
            comment.id !== ownComment.id,
        );

        return { ok: true };
      }

      throw new Error(
        `Unexpected request: ${path}`,
      );
    },
  );
});


afterEach(() => {
  vi.restoreAllMocks();
});


function setup() {
  return render(
    <LiveDocumentActivity id={documentId} />,
  );
}


async function ownArticle() {
  const comment = await screen.findByText(
    ownComment.body,
    {
      selector: "article p",
    },
  );

  const article = comment.closest("article");

  if (!article) {
    throw new Error(
      "Comment article was not rendered.",
    );
  }

  return within(article);
}


describe("Live document collaboration", () => {

  it(
    "loads comments and activity using authenticated requests",

    async () => {
      setup();

      expect(
        await screen.findByText(
          ownComment.body,
          {
            selector: "article p",
          },
        ),
      ).toBeInTheDocument();

      expect(
        await screen.findByText(
          activity.action,
        ),
      ).toBeInTheDocument();

      expect(api).toHaveBeenCalledWith(
        `${base}/comments`,

        expect.objectContaining({
          requiresAuth: true,

          query: {
            page: 1,
            size: 20,
          },
        }),
      );

      expect(api).toHaveBeenCalledWith(
        `${base}/timeline`,

        expect.objectContaining({
          requiresAuth: true,

          query: {
            page: 1,
            size: 20,
          },
        }),
      );

      expect(
        screen.getByText(/System/),
      ).toBeInTheDocument();
    },
  );


  it(
    "exposes edit and delete controls only for the current user's comments",

    async () => {
      setup();

      const own = await ownArticle();

      expect(
        own.getByRole("button", {
          name: "Edit",
        }),
      ).toBeInTheDocument();

      expect(
        own.getByRole("button", {
          name: "Delete",
        }),
      ).toBeInTheDocument();

      const other = await screen.findByText(
        otherComment.body,
        {
          selector: "article p",
        },
      );

      const article =
        other.closest("article");

      if (!article) {
        throw new Error(
          "Other user's comment was not rendered.",
        );
      }

      expect(
        within(article).queryByRole(
          "button",
          {
            name: "Edit",
          },
        ),
      ).not.toBeInTheDocument();

      expect(
        within(article).queryByRole(
          "button",
          {
            name: "Delete",
          },
        ),
      ).not.toBeInTheDocument();
    },
  );


  it(
    "rejects empty and whitespace-only comments",

    () => {
      setup();

      const save = screen.getByRole(
        "button",
        {
          name: "Save comment",
        },
      );

      expect(save).toBeDisabled();

      fireEvent.change(
        screen.getByLabelText(
          "Add comment",
        ),
        {
          target: {
            value: "   ",
          },
        },
      );

      expect(save).toBeDisabled();

      expect(
        api.mock.calls.some(
          ([, options]) =>
            options?.method === "POST",
        ),
      ).toBe(false);
    },
  );


  it(
    "creates a trimmed comment and refreshes the document activity",

    async () => {
      setup();

      await ownArticle();

      fireEvent.change(
        screen.getByLabelText(
          "Add comment",
        ),
        {
          target: {
            value: "  Invoice verified  ",
          },
        },
      );

      fireEvent.click(
        screen.getByRole("button", {
          name: "Save comment",
        }),
      );

      expect(api).toHaveBeenCalledWith(
        `${base}/comments`,
        {
          method: "POST",
          requiresAuth: true,

          body: {
            body: "Invoice verified",
          },
        },
      );

      expect(
        await screen.findByText(
          "Comment saved.",
        ),
      ).toBeInTheDocument();

      expect(
        await screen.findByText(
          "Invoice verified",
          {
            selector: "article p",
          },
        ),
      ).toBeInTheDocument();

      expect(
        screen.getByLabelText(
          "Add comment",
        ),
      ).toHaveValue("");

      await waitFor(() => {
        expect(
          api.mock.calls.filter(
            ([path]) =>
              path === `${base}/timeline`,
          ).length,
        ).toBeGreaterThan(1);
      });
    },
  );


  it(
    "edits an existing comment using its encoded identifier",

    async () => {
      setup();

      const own = await ownArticle();

      fireEvent.click(
        own.getByRole("button", {
          name: "Edit",
        }),
      );

      const input =
        screen.getByLabelText(
          "Edit comment",
        );

      expect(input).toHaveValue(
        ownComment.body,
      );

      fireEvent.change(input, {
        target: {
          value: "Updated evidence",
        },
      });

      const previousLoads =
        api.mock.calls.filter(
          ([path, options]) =>
            path === `${base}/comments` &&
            options?.method !== "POST",
        ).length;

      fireEvent.click(
        screen.getByRole("button", {
          name: "Save comment",
        }),
      );

      expect(api).toHaveBeenCalledWith(
        "/comments/comment%2F1",

        {
          method: "PATCH",
          requiresAuth: true,

          body: {
            body: "Updated evidence",
          },
        },
      );

      expect(
        await screen.findByText(
          "Comment saved.",
        ),
      ).toBeInTheDocument();

      await waitFor(() => {

        expect(
          screen.getByText(
            "Updated evidence",
            {
              selector: "article p",
            },
          ),
        ).toBeInTheDocument();

        expect(
          screen.queryByText(
            ownComment.body,
            {
              selector: "article p",
            },
          ),
        ).not.toBeInTheDocument();

        expect(
          api.mock.calls.filter(
            ([path, options]) =>
              path === `${base}/comments` &&
              options?.method !== "POST",
          ).length,
        ).toBeGreaterThan(previousLoads);

      });

      const updatedComment =
        screen.getByText(
          "Updated evidence",
          {
            selector: "article p",
          },
        );

      const article =
        updatedComment.closest("article");

      expect(article).not.toBeNull();

      expect(article).toHaveTextContent(
        "Edited",
      );

      expect(
        screen.getByLabelText(
          "Add comment",
        ),
      ).toHaveValue("");

      expect(
        screen.getByText(
          otherComment.body,
          {
            selector: "article p",
          },
        ),
      ).toBeInTheDocument();

      expect(
        api.mock.calls.filter(
          ([, options]) =>
            options?.method === "PATCH",
        ),
      ).toHaveLength(1);
    },
  );


  it(
    "cancels an edit without changing server data",

    async () => {
      setup();

      const own = await ownArticle();

      fireEvent.click(
        own.getByRole("button", {
          name: "Edit",
        }),
      );

      fireEvent.change(
        screen.getByLabelText(
          "Edit comment",
        ),
        {
          target: {
            value: "Uncommitted change",
          },
        },
      );

      fireEvent.click(
        screen.getByRole("button", {
          name: "Cancel",
        }),
      );

      expect(
        screen.getByLabelText(
          "Add comment",
        ),
      ).toHaveValue("");

      expect(
        screen.getByText(
          ownComment.body,
          {
            selector: "article p",
          },
        ),
      ).toBeInTheDocument();

      expect(
        api.mock.calls.some(
          ([, options]) =>
            options?.method === "PATCH",
        ),
      ).toBe(false);
    },
  );


  it(
    "does not delete a comment when confirmation is cancelled",

    async () => {
      setup();

      const own = await ownArticle();

      vi.mocked(window.confirm)
        .mockReturnValue(false);

      fireEvent.click(
        own.getByRole("button", {
          name: "Delete",
        }),
      );

      expect(
        api.mock.calls.some(
          ([, options]) =>
            options?.method === "DELETE",
        ),
      ).toBe(false);

      expect(
        screen.getByText(
          ownComment.body,
          {
            selector: "article p",
          },
        ),
      ).toBeInTheDocument();
    },
  );


  it(
    "deletes a confirmed comment and refreshes the list",

    async () => {
      setup();

      const own = await ownArticle();

      fireEvent.click(
        own.getByRole("button", {
          name: "Delete",
        }),
      );

      expect(api).toHaveBeenCalledWith(
        "/comments/comment%2F1",

        {
          method: "DELETE",
          requiresAuth: true,
        },
      );

      expect(
        await screen.findByText(
          "Comment deleted.",
        ),
      ).toBeInTheDocument();

      await waitFor(() => {

        expect(
          screen.queryByText(
            ownComment.body,
            {
              selector: "article p",
            },
          ),
        ).not.toBeInTheDocument();

        expect(
          screen.getByText(
            otherComment.body,
            {
              selector: "article p",
            },
          ),
        ).toBeInTheDocument();

      });
    },
  );


  it(
    "preserves an unsaved comment when the server rejects it",

    async () => {
      setup();

      await ownArticle();

      await screen.findByText(
        activity.action,
      );

      api.mockRejectedValueOnce(
        new Error(
          "Comment could not be saved",
        ),
      );

      fireEvent.change(
        screen.getByLabelText(
          "Add comment",
        ),
        {
          target: {
            value: "Unsaved evidence",
          },
        },
      );

      fireEvent.click(
        screen.getByRole("button", {
          name: "Save comment",
        }),
      );

      expect(
        await screen.findByRole("alert"),
      ).toHaveTextContent(
        "Comment could not be saved",
      );

      expect(
        screen.getByLabelText(
          "Add comment",
        ),
      ).toHaveValue("Unsaved evidence");

      expect(
        screen.queryByText(
          "Comment saved.",
        ),
      ).not.toBeInTheDocument();

      expect(
        screen.getByRole("button", {
          name: "Save comment",
        }),
      ).toBeEnabled();
    },
  );


  it(
    "renders empty comments and activity without fabricated records",

    async () => {
      api.mockResolvedValue({
        items: [],
        total: 0,
      });

      setup();

      expect(
        await screen.findByText(
          "No comments yet.",
        ),
      ).toBeInTheDocument();

      expect(
        await screen.findByText(
          "No recorded activity.",
        ),
      ).toBeInTheDocument();

      expect(
        screen.getByRole("button", {
          name: "Next comments",
        }),
      ).toBeDisabled();

      expect(
        screen.getByRole("button", {
          name: "Next events",
        }),
      ).toBeDisabled();
    },
  );


  it(
    "refreshes both comments and the activity timeline",

    async () => {
      setup();

      await ownArticle();

      await screen.findByText(
        activity.action,
      );

      const previousCommentLoads =
        api.mock.calls.filter(
          ([path]) =>
            path === `${base}/comments`,
        ).length;

      const previousTimelineLoads =
        api.mock.calls.filter(
          ([path]) =>
            path === `${base}/timeline`,
        ).length;

      fireEvent.click(
        screen.getByRole("button", {
          name: "Refresh",
        }),
      );

      await waitFor(() => {

        expect(
          api.mock.calls.filter(
            ([path]) =>
              path === `${base}/comments`,
          ).length,
        ).toBeGreaterThan(
          previousCommentLoads,
        );

        expect(
          api.mock.calls.filter(
            ([path]) =>
              path === `${base}/timeline`,
          ).length,
        ).toBeGreaterThan(
          previousTimelineLoads,
        );

      });
    },
  );

});
