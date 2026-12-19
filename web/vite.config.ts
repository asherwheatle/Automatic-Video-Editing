import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The Python server supplies the built files, so a user does not need Node.
export default defineConfig({
  plugins: [react()],
  build: { outDir: "../sermon_editor/static", emptyOutDir: true },
});
