// telegram.js <user number> <sender> <text>
// Sends a short message that a logged-in user sees right away.
// Called by sbbsctrl through jsexec.
"use strict";

if (argc < 3) {
	writeln("usage: telegram.js <user number> <sender> <text>");
	exit(2);
}
var number = parseInt(argv[0], 10);
if (!(number > 0 && number <= system.lastuser)) {
	writeln("unknown user: " + argv[0]);
	exit(2);
}
// An @ or Ctrl-A would act as a formatting code on the BBS.
var text = argv.slice(2).join(" ").replace(/[\x00-\x1f]/g, " ").replace(/@/g, "(at)");
var msg = "\x01n\x07\r\n\x01h\x01yMessage from \x01w" + argv[1] + "\x01y (" + system.timestr() + "):\r\n"
	+ "\x01n\x01c" + text + "\x01n\r\n";
if (!system.put_telegram(number, msg)) {
	writeln("message could not be saved");
	exit(1);
}
exit(0);
