# AgentOS runs without auth on the local cluster

AgentOS auth is off, and nothing is exposed beyond `localhost` through port-forward. The cluster is a personal, local learning setup, and auth would add friction with the os.agno.com control plane before it teaches anything. Do not expose this app on a network without first turning on `OS_SECURITY_KEY` or JWT auth. M6 adds `OS_SECURITY_KEY` as a lesson.
