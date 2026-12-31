-- Send one iMessage to a phone number. Only after the user approved this exact recipient and text.
-- Usage: osascript send-imessage.applescript [--dry-run] "+12025550123" "Text"
-- --dry-run checks the number and prints what would be sent, without opening Messages:
-- run it first and show its line to the user as the confirmation request.
-- AppleScript, not JXA: the JXA send fails with -1700 (Can't convert types).
-- The number must start with + and the country code; spaces, dashes, dots and brackets
-- are removed. A bare local number or an email address is refused, so a recipient is
-- never guessed.
-- "SENT" means Messages accepted it, not that it was delivered: ask the user.

on run argv
	set dryRun to false
	if (count of argv) > 0 then
		if item 1 of argv is "--dry-run" then
			set dryRun to true
			if (count of argv) > 1 then
				set argv to items 2 thru -1 of argv
			else
				set argv to {}
			end if
		end if
	end if
	if (count of argv) is not 2 then return "Usage: osascript send-imessage.applescript [--dry-run] \"+12025550123\" \"Text\". Nothing sent."
	set rawNumber to item 1 of argv
	set msgText to item 2 of argv
	if msgText is "" then return "ERROR: the text is empty. Nothing sent."
	set phoneNum to my cleanNumber(rawNumber)
	if phoneNum starts with "ERROR" then return phoneNum & " Nothing sent."
	if dryRun then return "DRY RUN, nothing sent. Would send by iMessage to " & phoneNum & ": " & msgText

	tell application "Messages"
		set acc to missing value
		try
			set acc to 1st account whose service type = iMessage and enabled is true
		end try
		if acc is missing value then return "ERROR: no enabled iMessage account. Nothing sent."
		send msgText to participant phoneNum of acc
	end tell
	return "SENT (accepted by Messages) to " & phoneNum & ": " & msgText & ". Ask the user whether it arrived."
end run

on cleanNumber(s)
	set out to ""
	repeat with ch in (characters of s)
		set c to ch as text
		if c is in {" ", "-", ".", "(", ")"} then
			-- separator: drop it
		else if "+0123456789" contains c then
			set out to out & c
		else
			return "ERROR: '" & s & "' is not a phone number (only digits, a leading +, spaces and dashes)."
		end if
	end repeat
	if out does not start with "+" then return "ERROR: '" & s & "' has no country code; write it with a leading + and country code so the recipient is not guessed."
	set digitCount to (length of out) - 1
	if (out is not "+") and ((text 2 thru -1 of out) contains "+") then return "ERROR: '" & s & "' has a + that is not at the start."
	if digitCount < 8 or digitCount > 15 then return "ERROR: '" & s & "' has " & digitCount & " digits; a phone number with country code has 8 to 15."
	return out
end cleanNumber
