// Extends Vitest's `expect` with jest-dom's DOM-specific matchers
// (toBeInTheDocument, toHaveTextContent, etc.) for every test file --
// loaded once via vite.config.ts's test.setupFiles, not imported per file.
import "@testing-library/jest-dom/vitest";
