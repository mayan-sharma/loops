Implement `response(hey_bob)` in `bob.py`.

Your task is to determine what Bob will reply to someone when they say something to him or ask him a question.

Bob only ever answers one of five things:

- **"Sure."**
  This is his response if you ask him a question, such as "How are you?"
  The convention used for questions is that it ends with a question mark.
- **"Whoa, chill out!"**
  This is his answer if you YELL AT HIM.
  The convention used for yelling is ALL CAPITAL LETTERS.
- **"Calm down, I know what I'm doing!"**
  This is what he says if you yell a question at him.
- **"Fine. Be that way!"**
  This is how he responds to silence.
  The convention used for silence is nothing, or various combinations of whitespace characters.
- **"Whatever."**
  This is what he answers to anything else.

## Details

- Return exactly one of the five replies above as a string, punctuation included.
- Leading and trailing whitespace (spaces, tabs, `\n`, `\r`) is ignored.
- A remark is a question when its last non-whitespace character is `?`; a `?` elsewhere
  does not count.
- A remark is yelled when it contains at least one letter and none of its letters are
  lowercase. Digits and punctuation alone are not yelling: `"1, 2, 3"` gets `"Whatever."`
  while `"1, 2, 3 GO!"` gets `"Whoa, chill out!"`.
