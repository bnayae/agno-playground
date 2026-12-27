Source videos/theme/terminal.tape
# The demo already runs in Kubernetes.
Sleep 500ms
Type "kubectl --context docker-desktop -n agno-demo get pods"
Enter
# "Now send one test question"
Sleep 8500ms
Type "make smoke"
Sleep 300ms
Enter
# Not FAIL: the recording then stops with an error, because the voice says that it passed.
Wait+Screen@4m /PASS smoke/
Sleep 1s
