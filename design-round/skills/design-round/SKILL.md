---
name: design-round
description: Use when the look, size, shape or place of something people will see is being chosen or changed, such as a button, an icon, a web page, a character, a 3D model, a picture or a film; when the user asks for designs or styles to pick from; or when blind testers or blind reviewers are to judge a look or say what is wrong with it.
---

# Design round

A round is drawings, testers, a write-up and the owner's pick. The owner is the person who decides how it looks, usually the user. **Code for a new look starts after the pick.**

## 1. Start from what is settled

Read the project's table of design decisions. A project without one gets one now, from what the owner has said: one line for each decision, in a file of the project's own docs. Drop every idea that breaks a line of it, or that needs a font, picture or logo the project may not ship. When the owner settles something new or changes their mind, change the table before going on.

## 2. Draw

Put each design on a real page at its real size, on a phone (360 px wide) and on a computer: at rest, opened, and after use. Put today's design beside it. Under every picture write one number: **how much of the screen it covers**, in percent, at rest and open, next to today's. A character, a picture or a film has no page: draw it at the size and angle people will see it.

## 3. Test

Start every tester with the script in this skill's folder (`<skill>` below), several at once. It needs the network and your Claude Code sign-in, so run it outside the Bash sandbox when that is on:

    bash <skill>/scripts/ask-tester.sh FOLDER QUESTION_FILE ANSWER_FILE

An agent from the Agent tool is not a blind tester, whatever its brief says: it is handed what the owner typed while you were working, and a list of skills and folders that names the project. FOLDER holds only that tester's pictures, under neutral names, outside any repo. Before a round, `bash <skill>/scripts/ask-tester.sh --probe WORD...`, with the words that would give the design away, must exit 0.

The first question is about one picture alone; ranking comes after.

- **Something to press:** "What is this, and what happens if you press it?" Among the choices are today's design and a plain button with a word on it.
- **A person, an animal or a character:** "What do you feel when you look at it? Does it look alive, or like something else, and what gives you that feeling?" Ask this before the story and the mistakes: testers asked only about those two do not say that a character looks stiff or strange, and the owner is then the first to see it.

**Judge a new look against the approved one, in the same test.** A mark alone says little: a look the owner has approved can still get 6 out of 10, and a pass mark of 7 would refuse it. Name the two A and B, and swap names and order between testers: in one round of two close versions, the one named "Q" won 6 times out of 6. The new look is ready when its marks, added up over all testers, are not below the approved one's.

## 4. Have a fresh agent write it up

Send the owner the picture sheets as soon as the drawings are final, with a line saying that the testers' answers follow. Until the sheets are sent, name no winner, not even in a progress note: an owner who reads a name there may pick it before any picture has reached them.

Whoever drew the designs is too close to them. Give a fresh agent every tester's full answers in one file, and what the owner has been told about this design so far. Ask for the message to the owner: plain words, under 200 of them, ending with one question, with these parts:

- which design came first, and by how much
- what people took each design for: every wrong guess, counted and in their words
- apart from those, what they said others might take it for, counted too
- the five worries most testers named, with their counts, the winner's too; the others that two or more named go in a list under the message
- for a person, an animal or a character, in that same list: every remark about how it looks, in the tester's words, even from one tester: what one tester says, the owner may say next
- what testers held against something already settled, with the count, in the message itself: the owner may not have seen what that decision does on the page
- what the owner was told before that this round does not bear out
- who the testers were: AI or people, and how many

Check its counts against the file, then send it word for word, the list under it included. Put a wrong count right, and save anything you would add for the owner's questions.

**"Others might" is a guess, not yet a weakness.** Before you call it one or offer to fix it, show new testers that picture alone, at its real size, and ask "What is this?" In one round six testers said that a character could pass for something else, and a new round was started to change it. Three new testers, shown it alone, all named it correctly.

## 5. Wait for the pick

The owner picks from the pictures. A new size, shape, place or thing that opens needs its own pick, however free a hand they gave: "push your limit" buys more drawings and more testers. While they are away, draw, test, and fix faults that leave the look alone.

If building shows that it must look different from the drawing, go back to step 2. Send pictures of the built thing, on a phone and on a computer, with the question whether to merge.
