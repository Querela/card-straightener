# Prompt 19: receive shared images in the installed app (mobile)

The question:

> In PWA mode for mobile devices, can the picker web app register itself as a receiver for image files?

The answer (summarised): yes on Android (Chrome, Edge, Samsung Internet) with the Web Share Target API (`share_target` in the manifest, a POST that the service worker receives); not on iOS/iPadOS or Firefox; `file_handlers` ("Open with") only on desktop Chromium. Three changes: the manifest entry, a service worker script for the POST (`workbox.importScripts` or `injectManifest`), and the picker opening the stored file at start-up.

The request:

> Yes, a plan please. Main focus in on mobile, not desktop Chromium.
> - 2. The `workbox.importScripts: ['share-target-sw.js']` approach also sounds sensible.
> - 1. I would say, JSON should not be shared as it assumes there is an image already loaded or can be loaded from the metadata. Seems a bit fuzzy, better to only focus on images.
