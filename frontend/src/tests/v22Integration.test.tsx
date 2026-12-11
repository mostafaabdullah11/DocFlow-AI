import {

  afterEach,

  describe,

  expect,

  it,

} from "vitest";

import {

  render,

  screen,

  cleanup,

} from "@testing-library/react";

import {

  commitTheme,

  isTheme,

  readTheme,

  resolveTheme,

} from "../context/ThemeContext";

import {

  OriginalShowcase,

} from "../components/common/OriginalDesign";

import {

  hasPermission,

  type User,

} from "../types/auth";


afterEach(() => {

  cleanup();

  localStorage.removeItem(
    "docflow.theme.v22",
  );

  delete document.documentElement.dataset.theme;

});


describe(
  "V22 design and permission contracts",
  () => {

    it(
      "uses the original sample showcase",
      () => {

        render(
          <OriginalShowcase />,
        );

        expect(
          screen.getByText("Sample data"),
        ).toBeInTheDocument();

        expect(
          screen.getByText("98.4%"),
        ).toBeInTheDocument();

      },
    );


    it(
      "resolves system and explicit themes",
      () => {

        expect(
          resolveTheme("LIGHT", true),
        ).toBe("light");

        expect(
          resolveTheme("DARK", false),
        ).toBe("dark");

        expect(
          resolveTheme("SYSTEM", true),
        ).toBe("dark");

        expect(
          isTheme("invalid"),
        ).toBe(false);

      },
    );


    it(
      "persists only the non-secret preference",
      () => {

        commitTheme("DARK");

        expect(
          readTheme(),
        ).toBe("DARK");

        expect(
          document.documentElement.dataset.theme,
        ).toBe("dark");

      },
    );


    it(
      "fails closed without a server permission",
      () => {

        const user: User = {

          id: "u",

          company_id: "c",

          full_name: "User",

          email: "u@example.com",

          role: "OWNER",

          is_active: true,

          created_at: null,

        };


        expect(

          hasPermission(
            user,
            "audit:view",
          ),

        ).toBe(false);


        expect(

          hasPermission(
            {
              ...user,
              permissions: ["audit:view"],
            },
            "audit:view",
          ),

        ).toBe(true);


        expect(

          hasPermission(
            {
              ...user,
              is_active: false,
              permissions: ["audit:view"],
            },
            "audit:view",
          ),

        ).toBe(false);

      },
    );

  },
);
