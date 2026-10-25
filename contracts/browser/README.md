# Mocked browser contracts

After building frontend, run `npm ci` here, `npx --no-install playwright install --with-deps chromium`, then `npm test`. The pinned Playwright version is in package-lock.json. Each script serves the built frontend locally, injects synthetic authentication/configuration and intercepts API requests. Unexpected external requests abort and fail the test.

Chat verifies interrupted continuation, request failure/draft retention and retry state. Jobs verifies creation, human continuation, history/log views and navigation. Signals verifies creation, editing and detail navigation. These are UI contracts against fixtures, not live authentication or backend integration. The local sandbox can provide CHROMIUM_EXECUTABLE_PATH and CHROMIUM_ARGS_JSON for its installed browser; normal CI uses Playwright's managed Chromium.

The fourth metadata script checks build revision identity and that building leaves tracked frontend source clean. Frontend Prettier owns formatting for these JavaScript fixtures.
