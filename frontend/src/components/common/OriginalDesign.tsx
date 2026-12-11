import {
  createElement,
  useMemo,
} from "react";

import type {
  ReactNode,
} from "react";

import {
  showcaseMarkup,
} from "virtual:docflow-gui";


// Only static markup from the original design reference.
// No document, API, OCR or user-generated HTML is rendered.

const tags = new Set([
  "aside",
  "div",
  "span",
  "h2",
  "p",
  "svg",
  "defs",
  "linearGradient",
  "path",
  "stop",
  "rect",
  "circle",
  "line",
  "polyline",
  "polygon",
  "ellipse",
]);


const attributes: Record<string, string> = {

  class: "className",

  id: "id",

  d: "d",

  fill: "fill",

  stroke: "stroke",

  "stroke-width": "strokeWidth",

  "stroke-linecap": "strokeLinecap",

  "stroke-linejoin": "strokeLinejoin",

  viewbox: "viewBox",

  offset: "offset",

  "stop-color": "stopColor",

  "stop-opacity": "stopOpacity",

  x1: "x1",
  x2: "x2",
  y1: "y1",
  y2: "y2",

  x: "x",
  y: "y",

  rx: "rx",
  ry: "ry",

  cx: "cx",
  cy: "cy",

  r: "r",

  width: "width",
  height: "height",

  points: "points",

  "fill-rule": "fillRule",

  "clip-rule": "clipRule",

};


function convert(
  node: Node,
  key: number,
): ReactNode {

  if (node.nodeType === 3) {
    return node.textContent;
  }

  if (
    !(node instanceof Element)
    && node.nodeType !== 1
  ) {

    return null;

  }

  const element = node as Element;

  if (!tags.has(element.localName)) {

    throw new Error(
      "Unexpected design element: "
      + element.localName,
    );

  }

  const props: Record<string, unknown> = {
    key,
  };


  for (
    const attribute
    of Array.from(element.attributes)
  ) {

    if (attribute.name === "style") {

      const style = attribute.value.match(
        /^\s*height\s*:\s*(\d+(?:\.\d+)?%)\s*;?\s*$/,
      );

      if (!style) {

        throw new Error(
          "Unsupported design style",
        );

      }

      props.style = {
        height: style[1],
      };

    } else if (
      attributes[
        attribute.name.toLowerCase()
      ]
    ) {

      props[
        attributes[
          attribute.name.toLowerCase()
        ]
      ] = attribute.value;

    } else {

      throw new Error(
        "Unsupported design attribute: "
        + attribute.name,
      );

    }

  }


  return createElement(

    element.localName,

    props,

    Array.from(
      element.childNodes,
    ).map(convert),

  );

}


export function designNodes(
  markup: string,
): ReactNode[] {

  const document = new DOMParser()
    .parseFromString(
      markup,
      "text/html",
    );

  return Array.from(
    document.body.childNodes,
  ).map(convert);

}


export function OriginalShowcase() {

  const nodes = useMemo(
    () => designNodes(showcaseMarkup),
    [],
  );

  return <>{nodes}</>;

}


export function OriginalIcon({
  markup,
  className,
}: {
  markup: string;
  className: string;
}) {

  const document = useMemo(

    () => new DOMParser().parseFromString(

      `<svg>${markup}</svg>`,

      "text/html",

    ),

    [markup],

  );

  const children = useMemo(

    () => Array.from(

      document.body.firstElementChild
        ?.childNodes ?? [],

    ).map(convert),

    [document],

  );

  return (

    <svg
      className={className}
      fill="none"
      stroke="currentColor"
      strokeWidth="1.9"
      viewBox="0 0 24 24"
      aria-hidden="true"
    >

      {children}

    </svg>

  );

}
