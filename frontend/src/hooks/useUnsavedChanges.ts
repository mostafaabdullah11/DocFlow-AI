import { useEffect } from "react";

import { useBlocker } from "react-router-dom";

import { getAccessToken } from "../services/api";


const message =
  "You have unsaved changes. Leave this page and discard them?";

const guards = new Set<symbol>();


export function confirmSignOut() {

  return guards.size === 0
    || window.confirm(message);

}


export function useUnsavedChanges(
  unsaved: boolean,
) {

  const blocker = useBlocker(({
    currentLocation,
    nextLocation,
  }) => {

    // An expired session or confirmed sign-out
    // must always be able to reach the login page.

    if (
      nextLocation.pathname === "/login"
      && !getAccessToken()
    ) {
      return false;
    }

    return unsaved && (

      currentLocation.pathname !== nextLocation.pathname

      || currentLocation.search !== nextLocation.search

      || currentLocation.hash !== nextLocation.hash

    );

  });


  useEffect(() => {

    if (blocker.state === "blocked") {

      if (window.confirm(message)) {

        blocker.proceed();

      } else {

        blocker.reset();

      }

    }

  }, [blocker]);


  useEffect(() => {

    if (!unsaved) return;

    const key = Symbol();

    guards.add(key);

    const beforeUnload = (
      event: BeforeUnloadEvent,
    ) => {

      event.preventDefault();

      event.returnValue = "";

    };

    window.addEventListener(
      "beforeunload",
      beforeUnload,
    );

    return () => {

      guards.delete(key);

      window.removeEventListener(
        "beforeunload",
        beforeUnload,
      );

    };

  }, [unsaved]);

}