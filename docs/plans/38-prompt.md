# Prompt of plan 38

> I would like a QR code to share the current web address of the whole application. It could live in the footer of the landing page on the right side, maybe a stylized QR code.
> I want the QR code to use the current domain (as it is in the browser) or fall back to the configurable `https://querela.github.io/card-straightener/`. I mainly want it from the browser if I decide to put the server behind 1+ reverse-proxies and before deployment, I won't always know the final domain, so it should use the one it is currently served from or available at.
> Clicking on the QR code icon in the footer it should pop up a dialog with a large qr code (optionally brightening the screen if possible in PWA) and also below it the web address that is encoded in the qr code.

Answers to questions: on localhost the public address, with a note; round dots with the card in the middle; work from `main` in an own git worktree.
