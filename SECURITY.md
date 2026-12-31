# Security

Run Fun on a trusted local network. The default launcher listens on all IPv4 interfaces. Use `--host 127.0.0.1` for one device. The bundled server uses HTTP and WS. Keep it off the public Internet.

Python modules and their browser code run with the privileges of the server and page. Inspect them before installation or validation. A TV code grants access to the public room view. Save files contain names and results and can be edited. Keep tokens, room links and saves out of logs and public reports.

Version 1.0 limits HTTP write bodies to 2 MiB and player WebSocket messages to 128 KiB. Each player can send a burst of 60 messages and replenishes 30 per second. These limits do not provide network isolation or HTTP request throttling.

## Private reports

Contact [Danko118](https://github.com/Danko118) privately using GitHub private vulnerability reporting if enabled or a private contact published by the maintainer. If no private channel is listed, open an issue requesting one without disclosing details. Include the affected release, platform, impact and minimal steps in the private report.
