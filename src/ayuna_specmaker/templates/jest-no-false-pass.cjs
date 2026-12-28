// For Jest: fails a run with tests that the results file wrongly shows as passed: planned (`test.todo`) and
// expected to fail (`test.failing`).
// In package.json: "jest": {"reporters": ["default", "jest-junit", "./jest-no-false-pass.cjs"]}
module.exports = class {
  onRunComplete(_, results) {
    const wrong = results.testResults.flatMap((file) => file.testResults).filter((t) => t.status === "todo" || t.failing);
    if (wrong.length) {
      this.error = new Error(`not proven, remove or finish these tests: ${wrong.map((t) => t.fullName).join("; ")}`);
      console.error(this.error.message);
    }
  }

  getLastError() {
    return this.error;
  }
};
