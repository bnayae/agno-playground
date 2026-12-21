# AgentOS runs without auth on the local cluster

AgentOS auth is off, and nothing is exposed beyond `localhost` through port-forward. The cluster is a personal, local learning setup, and auth would add friction with the os.agno.com control plane before it teaches anything. Do not expose this app on a network without first turning on `OS_SECURITY_KEY` or JWT auth. M6 adds `OS_SECURITY_KEY` as a lesson.

## M6 result

Auth stays off by default. `make auth-on` turns on `OS_SECURITY_KEY` from Secret `os-security`; `make auth-off` removes it. Found: the key guards our own routes too (`/profile`, `/evaluate`, `/review`, `/feedback`), not only the AgentOS API. The scripts send the bearer, but a browser form cannot, so the review and feedback pages stop working while auth is on. That is the lesson: a bearer-token API and plain HTML forms do not mix; real use needs a login (session cookie or JWT) in front of the forms. agno needs `pyjwt` for any auth mode.
