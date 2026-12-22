# Security policy

Please report vulnerabilities privately through GitHub: **Security -> Report a vulnerability** on this repository. Do not open a public issue for them.

Running this project:

- This agent controls the mouse and keyboard through pyautogui, so run it where a wrong click is harmless. The model key is read from the environment (`GROQ_API_KEY`); never commit it. `agent.log` and `screenshots/` record runs from the author's machine.
- Secrets (API keys, tokens) belong in environment variables, never in the repository. CodeQL and Dependabot are enabled on this repository.
