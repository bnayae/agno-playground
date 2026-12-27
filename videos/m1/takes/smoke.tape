Source videos/theme/terminal.tape
# The demo already runs in Kubernetes.
Sleep 500ms
Type "kubectl --context docker-desktop -n agno-demo get pods"
Enter
# "Now send one test question"
Sleep 8500ms
Type "make smoke"
Sleep 1s
Enter
Wait+Screen@10m /(PASS|FAIL) smoke/
Sleep 1s
