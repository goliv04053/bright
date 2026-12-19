# Security policy

## Supported versions

Only the latest release of Bright gets security fixes. Before reporting, check that the problem
still happens with the latest AppImage from the
[releases page](https://github.com/goliv04053/bright/releases/latest) or with the `main` branch.

## Reporting a vulnerability

Please **don't** open a public issue, discussion or pull request for a security problem.

Report it privately through GitHub instead:

1. Open the [Security tab](https://github.com/goliv04053/bright/security) of this repository.
2. Click **Report a vulnerability**.
3. Describe what is affected, how to reproduce it, and what an attacker could do with it.

Bright is a small project kept by one person in their free time. You should get a first reply
within 14 days. Once a fix is released, the advisory is published with credit to you, unless you
prefer to stay anonymous.

## What counts

Bright downloads pages, posts and media from imageboards and forums that anyone can write to, so
it has to treat everything it receives as untrusted. Good reports include:

- a post, page, file name or media file from a site that makes Bright run code, read or write
  files outside its own folders, or crash in a way someone could repeat on purpose;
- cookies, browser-check passes, post passwords or other data of one site being sent to another;
- the WebKit windows (site pages, browser checks, captchas) getting access they shouldn't have;
- problems in how the AppImage is built or updated (for example, its update information).

Not security problems (open a normal issue for these):

- a site blocking Bright, asking for a captcha or a browser check;
- content on a site that you find offensive (report it to that site);
- bugs in GTK, Libadwaita or WebKitGTK themselves (report them upstream; tell us if Bright should
  work around one).
