import next from "eslint-config-next/core-web-vitals";
export default [
  ...next,
  /* Full navigations reset workspace query caches and editor history. */ {
    rules: { "@next/next/no-html-link-for-pages": "off" },
  },
  { ignores: [".cache/**", "test-results/**"] },
];
