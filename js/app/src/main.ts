import { greeting } from "@hello-bazel/hello";

const app = document.querySelector<HTMLElement>("#app");
if (app === null) {
  throw new Error("missing #app mount point");
}

app.textContent = greeting("Bazel");
