import {
  fireEvent,
  render,
  screen,
  waitFor,
  within,
} from "@testing-library/react";

import {
  afterAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from "vitest";

import { MemoryRouter } from "react-router-dom";

import { apiRequest } from "../../services/api";

import FinancialCopilot from "./FinancialCopilot";


vi.mock("../../services/api", () => ({
  apiRequest: vi.fn(),

  isApiClientError: (error: unknown) =>
    typeof error === "object"
    && error !== null
    && "status" in error,
}));


const api = vi.mocked(apiRequest);

const originalScroll = Object.getOwnPropertyDescriptor(
  HTMLElement.prototype,
  "scrollIntoView",
);


const suggestions = [
  {
    intent: "total_spend",
    en: "Show total spend",
    ar: "اعرض إجمالي الإنفاق",
  },
];


const result = {
  language: "en",
  intent: "monthly_trend",
  intent_confidence: 0.95,

  answer_text: "Total spending is 500 EGP.",

  explanation: "Calculated from approved records.",

  source: "postgresql",

  slots: {
    currency: "EGP",
  },

  data: [
    {
      document_id: "doc/100",
      supplier_name: "Example Supplier",
      gross: "500.00",
      currency: "EGP",
    },
  ],

  citations: [
    {
      document_id: "doc/100",
      label: "Invoice INV-100",
    },
  ],

  suggestions,

  chart_spec: {
    type: "bar",
    currency: "EGP",
    x: ["January", "February"],
    y: [200, 300],
  },

  total: 1,
};


function deferred<T>() {
  let resolve!: (value: T) => void;

  const promise = new Promise<T>(done => {
    resolve = done;
  });

  return { promise, resolve };
}


beforeEach(() => {
  api.mockReset();

  Object.defineProperty(
    HTMLElement.prototype,
    "scrollIntoView",
    {
      configurable: true,
      value: vi.fn(),
    },
  );

  api.mockImplementation(async path => {
    if (path === "/copilot/suggestions") {
      return suggestions;
    }

    if (path === "/copilot/query") {
      return result;
    }

    throw new Error(
      `Unexpected request: ${path}`,
    );
  });
});


afterAll(() => {
  if (originalScroll) {
    Object.defineProperty(
      HTMLElement.prototype,
      "scrollIntoView",
      originalScroll,
    );
  } else {
    Reflect.deleteProperty(
      HTMLElement.prototype,
      "scrollIntoView",
    );
  }
});


function setup() {
  return render(
    <MemoryRouter>
      <FinancialCopilot />
    </MemoryRouter>,
  );
}


async function openCopilot() {
  fireEvent.click(
    screen.getByRole("button", {
      name: "Open Financial Copilot",
    }),
  );

  await screen.findByRole("button", {
    name: "Show total spend",
  });
}


function conversation() {
  return within(
    screen.getByLabelText("Copilot conversation"),
  );
}


function question() {
  return screen.getByRole("textbox", {
    name: "Financial question",
  });
}


function send(value: string) {
  fireEvent.change(question(), {
    target: { value },
  });

  fireEvent.click(
    screen.getByRole("button", {
      name: "Send question",
    }),
  );
}


describe("Financial Copilot live interaction", () => {

  it("does not load suggestions until opened", async () => {
    setup();

    expect(api).not.toHaveBeenCalled();

    await openCopilot();

    expect(api).toHaveBeenCalledWith(
      "/copilot/suggestions",

      expect.objectContaining({
        requiresAuth: true,
      }),
    );

    expect(
      screen.getByText("Read-only assistant"),
    ).toBeInTheDocument();
  });


  it("disables submission for an empty question", async () => {
    setup();

    await openCopilot();

    const button = screen.getByRole(
      "button",
      {
        name: "Send question",
      },
    );

    expect(button).toBeDisabled();

    fireEvent.change(question(), {
      target: { value: "   " },
    });

    expect(button).toBeDisabled();
  });


  it("submits a normalized question and displays evidence", async () => {
    setup();

    await openCopilot();

    send("  Show my spending  ");

    expect(api).toHaveBeenCalledWith(
      "/copilot/query",

      expect.objectContaining({
        method: "POST",
        requiresAuth: true,
        timeoutMs: 30000,

        body: {
          question: "Show my spending",
        },
      }),
    );

    expect(
      await conversation().findByText(
        result.answer_text,
      ),
    ).toBeInTheDocument();

    expect(
      conversation().getByText(
        "Invoice INV-100",
      ),
    ).toHaveAttribute(
      "href",
      "/documents/doc%2F100",
    );

    expect(
      conversation().getByText(
        "Example Supplier",
      ),
    ).toBeInTheDocument();

    expect(
      conversation().getByText(
        "500.00",
      ),
    ).toBeInTheDocument();

    expect(
      conversation().getByText("95.0%"),
    ).toBeInTheDocument();
  });


  it("supports Arabic suggested questions", async () => {
    setup();

    await openCopilot();

    fireEvent.click(
      screen.getByRole("button", {
        name: "AR",
      }),
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: suggestions[0].ar,
      }),
    );

    await waitFor(() => {
      expect(api).toHaveBeenCalledWith(
        "/copilot/query",

        expect.objectContaining({
          body: {
            question: suggestions[0].ar,
          },
        }),
      );
    });

    await conversation().findByText(
      result.answer_text,
    );
  });


  it.each([
    [429, /Rate limit reached/],
    [403, /Your role does not have permission/],
    [500, /Copilot could not answer/],
  ])(
    "handles HTTP %s without losing the question",

    async (status, expectedMessage) => {
      setup();

      await openCopilot();

      api.mockRejectedValueOnce({
        status,
      });

      send("Show spending");

      expect(
        await screen.findByRole("alert"),
      ).toHaveTextContent(expectedMessage);

      expect(question()).toHaveValue(
        "Show spending",
      );
    },
  );


  it("prevents duplicate submissions while processing", async () => {
    setup();

    await openCopilot();

    const reply = deferred<typeof result>();

    api.mockReturnValueOnce(reply.promise);

    send("First question");

    expect(
      screen.getByRole("button", {
        name: "Send question",
      }),
    ).toBeDisabled();

    fireEvent.change(question(), {
      target: { value: "Second question" },
    });

    fireEvent.keyDown(question(), {
      key: "Enter",
    });

    expect(
      api.mock.calls.filter(
        ([path]) => path === "/copilot/query",
      ),
    ).toHaveLength(1);

    reply.resolve(result);

    await conversation().findByText(
      result.answer_text,
    );
  });


  it("aborts a pending request when conversation is cleared", async () => {
    setup();

    await openCopilot();

    const reply = deferred<typeof result>();

    api.mockReturnValueOnce(reply.promise);

    send("Pending question");

    const request = api.mock.calls.find(
      ([path]) => path === "/copilot/query",
    );

    expect(
      request?.[1]?.signal?.aborted,
    ).toBe(false);

    fireEvent.click(
      screen.getByRole("button", {
        name: "New conversation",
      }),
    );

    expect(
      request?.[1]?.signal?.aborted,
    ).toBe(true);

    expect(
      conversation().queryByText(
        "Pending question",
      ),
    ).not.toBeInTheDocument();

    reply.resolve(result);

    expect(
      conversation().getByText(
        "What would you like to know?",
      ),
    ).toBeInTheDocument();
  });


  it("closes with Escape", async () => {
    setup();

    await openCopilot();

    fireEvent.keyDown(document, {
      key: "Escape",
    });

    expect(
      screen.queryByRole("button", {
        name: "Close Financial Copilot",
      }),
    ).not.toBeInTheDocument();

    expect(
      screen.getByRole("button", {
        name: "Open Financial Copilot",
      }),
    ).toHaveFocus();
  });


  it("retries failed suggestion loading", async () => {
    api.mockRejectedValueOnce(
      new Error("Unavailable"),
    );

    setup();

    fireEvent.click(
      screen.getByRole("button", {
        name: "Open Financial Copilot",
      }),
    );

    expect(
      await screen.findByRole("alert"),
    ).toHaveTextContent(
      "Suggested questions could not be loaded.",
    );

    fireEvent.click(
      screen.getByRole("button", {
        name: "Retry",
      }),
    );

    expect(
      await screen.findByRole("button", {
        name: "Show total spend",
      }),
    ).toBeInTheDocument();
  });

});