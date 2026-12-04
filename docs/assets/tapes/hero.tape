# The README hero demo: a made-up quote fails the check, the real one passes.
# Every line of output is the real eatlas CLI, recorded by VHS. Regenerate with
#   uv run --locked python tools/record_demos.py
# which builds the wheel, puts that eatlas on PATH and runs this tape in an
# empty /tmp/eatlas-demo folder. It runs the same eatlas commands as
# docs/assets/demo-transcript.txt, and their output lines match it.

Output hero.gif
Require eatlas

Set Shell bash
Set Theme "GitHub Dark"
Set FontSize 18
Set Width 1100
Set Height 440
Set Padding 24
Set TypingSpeed 25ms
Set WaitPattern /^\$\s*$/

# The two input files, written off screen and shown with cat below.
Hide
Type "PS1='$ '" Enter
Type `printf '%s\n' 'The field team counted 12 herons at dawn on the north marsh.' > notes.txt` Enter
Type `printf '%s\n' 'The team "counted 15 herons at dawn" [S1#B1].' > report.md` Enter
Type "clear" Enter
Wait
Show

Type "cat notes.txt" Enter
Wait
Sleep 600ms
Type "eatlas capture notes.txt --format text --out demo-run" Enter
Wait
Sleep 800ms
Type "cat report.md" Enter
Wait
Sleep 700ms
Type `eatlas check report.md --run demo-run; echo "exit code $?"` Enter
Wait
Sleep 2s
Type `echo 'The team "counted 12 herons at dawn" [S1#B1].' > report.md` Enter
Wait
Sleep 500ms
Type `eatlas check report.md --run demo-run; echo "exit code $?"` Enter
Wait
Sleep 2s
