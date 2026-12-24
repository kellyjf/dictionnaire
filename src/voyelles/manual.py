"""Shared text for the offline Help window and the illustrated user manual."""
from typing import NamedTuple


class Topic(NamedTuple):
    title: str
    route: str
    intro: str
    sections: tuple[tuple[str, str], ...]
    tip: str
    related: tuple[str, ...]


CHAPTERS = {
    'First steps': ('start', 'audio', 'lesson', 'map'),
    'Vowel practice': ('practice', 'pairs', 'nasal', 'live', 'calibrate'),
    'Words and phrases': ('consonants', 'links', 'rhythm'),
    'Your practice habit': ('daily', 'progress'),
    'Quick reference': ('fix', 'settings', 'keys'),
}

TOPICS = {
    'start': Topic('Find your way around', 'Practice',
        'Try a two-word lesson first. You can use the built-in guides right away and save your own examples later.', (
            ('Choose an activity on the left', 'Open **Audio** to check your sound. Then choose **Start · tu / tout** in the practice library.'),
            ('Follow the large symbol', 'The word tells you what to listen for. The symbol between slashes shows the sound to hold.'),
            ('Listen, record and compare', 'Use the buttons along the bottom. Read the message just above them for one change to try.'),
        ), 'Click the **?** beside Settings or press **F1** for help with the current screen. Search for a topic or open any of the PDF guides there.',
        ('audio', 'lesson')),
    'audio': Topic('Check your sound', 'Practice  /  Audio',
        'Put on headphones so the microphone picks up only you. Start with a short sentence at your usual speaking volume.', (
            ('Choose where to listen', 'Open **Audio** at the top of Practice. Choose your **Microphone** and **Output**. If you are unsure, try **System default** for both.'),
            ('Say “Bonjour, ça va ?”', 'Click **Test mic** and speak for two seconds. Allow microphone access if asked. Look for green on the meter. The thin line marks your loudest moment.'),
            ('Play it back', 'Click **Play test**. Can you hear the whole phrase clearly? If it sounds faint, move closer. If it crackles or reaches red, move back a little and try again.'),
            ('Check the French voice', 'Click **Test voice**. You should hear “Bonjour.” Choose **Use devices** to keep these choices, or **Cancel** to go back to the previous ones.'),
        ), 'The test recording stays out of your scores and disappears when you close Audio. Reopen Audio after connecting a new headset.',
        ('lesson', 'fix')),
    'lesson': Topic('Say tu and tout', 'Practice  /  Start · tu / tout',
        'The French u in tu and ou in tout both use rounded lips. The trick is to move your tongue while keeping your lips rounded.', (
            ('Listen for the difference', 'Click **Start · tu / tout**. Listen to **tu**. Use the two buttons under **Compare sounds** to hear the pair. **Replay target** brings you back to the assigned word.'),
            ('For tu, start with the vowel in si', 'Hold an “ee” sound. Keep your tongue high and forward as you round your lips. That gives you **/y/**. Click **Record** and hold just that vowel for about a second. Leave off the t.'),
            ('Listen to yourself', 'Choose **Replay me**, then **Replay target**. If the message suggests a change, choose **Try again**. After a match, choose **Next**. You can also **Skip** a difficult sound.'),
            ('For tout, move your tongue back', 'Keep your lips rounded and draw your tongue back for **/u/**. Record the vowel alone. Now say both whole words to yourself. Can you still hear the difference?'),
        ), 'Turn on **Mouth position** above the map. The dot in the drawing shows where to aim your tongue. The lower picture shows the shape of your lips.',
        ('map', 'practice')),
    'map': Topic('Read the vowel map', 'Practice  /  Vowel map',
        'Start with the orange dot and the thick outline. You can ignore the numbers along the edges while you learn.', (
            ('Find your target', 'The thick outline marks the sound you are aiming for. The **orange dot** shows your recording. Blue outlines are the Male guide, dashed pink ones the Female guide. Green rings are your saved targets.'),
            ('Try one small adjustment', 'Suppose you aim for **/y/** in **tu** and the dot lands near **/u/** in **tout**. Keep your lips rounded, move your tongue forward a little and record again. Listen for the change.'),
            ('Watch for movement', 'Left suggests a more forward tongue position. Down suggests a more open mouth. A long **Vowel trail** can mean your sound is changing. Try holding the same vowel from start to finish.'),
        ), 'The map estimates sound. It cannot see your mouth or tell how a listener would hear you. Use the spoken example and **Replay me** alongside the picture.',
        ('live', 'settings')),
    'practice': Topic('Choose what to record', 'Practice  /  Exercise',
        'Sometimes you hear a word but record only its vowel. The exercise you choose determines how much to say.', (
            ('Free practice with one vowel', 'Choose **Free practice**, then a **Sound**. Under **Listen to**, choose **Vowel**. Click **Hear target**, then **Record**. Hold the vowel for a second and look for the orange dot.'),
            ('Free practice with a word or phrase', 'Choose **Word** or **Phrase** under **Listen to**. Now repeat the whole example. You have five seconds. Use **Replay me** to compare by ear. There is no score for this recording.'),
            ('A six-round drill', 'Choose a **Drill** under **Exercise**. Try /y/ and /u/ for **rue** and **roue**. Listen to the word, then hold its vowel alone. Choose **Next** after a match, or **Skip** to move on. **New set** shuffles the examples.'),
            ('How first tries work', 'Only your first clear reading of the round counts. If the app cannot get a steady reading, try again. A later match lets you move on, but the first result stays in Progress.'),
        ), 'Replay a take before you change the prompt. A new prompt clears the last recording. Changing the **Guide** starts a fresh drill.',
        ('lesson', 'pairs')),
    'pairs': Topic('Listen for one sound', 'Practice  /  Minimal pairs',
        'Minimal pairs are words that differ by just one sound. A listening round lets you find out whether you can hear that difference.', (
            ('Find a pair', 'Type a word in **Find a word** and select a row. Try **tu**. If the list is empty, clear your search and broaden the filters. The count shows how many exercises match.'),
            ('Identify the word', 'Choose **Identify the word** and click **Hear target**. Pick the word you heard. Your first answer counts. Click each word again to compare the sounds and read the examples.'),
            ('Say the whole word', 'Switch to **Listen and repeat**. Choose a word to hear it, then use **Record 3 s** and **Replay me**. You judge the result. Choose **Practice target sentence** to hear the word in context with a reference recording.'),
            ('Let Voyelles choose', '**Listening assessment** offers up to 30 questions from the filtered list. **Adaptive review** gives you up to 10, bringing back missed words and words due for review. Skip anything you cannot hear clearly.'),
        ), 'When a word comes easily, it will wait longer before coming back. If there is nothing due, clear the filters or try an ordinary listening round.',
        ('nasal', 'progress')),
    'nasal': Topic('Tell nasal vowels apart', 'Practice  /  Exercise  /  Nasal vowels',
        'Listen to vin, vent and vont. The first sound stays the same. Pay attention to how each word ends.', (
            ('Start with three examples', 'Choose **Listen and repeat**. Select the **vin · vent · vont** group. If you see a different trio, use **Next** until these words appear. Click each word to hear it.'),
            ('Repeat the whole word', 'Choose **Replay target**, then **Record word**. Let the vowel carry through the end of the word. Avoid adding a separate n or m sound. Listen back with **Replay me**.'),
            ('Try a listening quiz', 'Switch to **Identify the word**. Choose what you heard with a click or the number keys **1**, **2** and **3**. After the first choice, click the words to compare them. Then choose **Next**.'),
            ('Make it easier', 'If three choices are too many, choose a pair such as **pain** and **pont**. Try **beau** and **bon** to compare an ordinary vowel with a nasal one.'),
        ), 'Only the listening quiz earns a score. Some French speakers pronounce **brin** and **brun** alike. Skip that optional pair if the voice makes them sound the same.',
        ('pairs', 'progress')),
    'live': Topic('Hold a steady vowel', 'Practice  /  Activities  /  Live targets',
        'In Live targets the dot moves as you speak. Try to hold it inside the green ring long enough for the bar to fill.', (
            ('Pick a sequence', 'Try **/i/ → /y/ → /u/**. Choose a guide and click **Hear target** before you start. You can use **Personal** once you have distinct saved examples for all the vowels in the sequence.'),
            ('Follow the dot', 'Choose **Start microphone** and hold the vowel at a comfortable volume. Make a small change to your lips or tongue. Watch which way the orange dot moves.'),
            ('Let the bar fill', 'Stay inside the green ring for one second. The next sound appears automatically. If the dot leaves the ring or the sound breaks up, the bar starts over. **Skip** moves on.'),
            ('Try the longer hold', 'When one second feels easy, stop the microphone. Turn on **Steady vowel · 2 s** and start again. This time, keep the dot still as well as inside the ring.'),
        ), 'Take a breath between sounds. Live targets is for experimenting. It leaves your scores and saved examples alone.',
        ('map', 'calibrate')),
    'calibrate': Topic('Save your own guides', 'Calibration',
        'Calibration gives you a personal point of comparison. Start when you can comfortably make two different sounds and repeat each one.', (
            ('Choose the sounds', 'In **Free practice** choose /i/ for the group /i/, /y/ and /u/. Open **Calibration** and click **Calibrate**. If you arrive during a drill, **Resume practice** returns to it. **Start calibration** ends that set.'),
            ('Make three recordings', 'Choose **Average 3** in **Settings**. Start the vowel before pressing **Record**. Hold it steady for both seconds until you see **You can stop**. Choose **Replay me**. If it sounds right, choose **Accept take**. A retry keeps your earlier accepted takes.'),
            ('Save the set', 'On the third recording choose **Save average**. The bar confirms which vowel was saved and shows the next one. Repeat for each vowel. **Ready** means Voyelles can tell the saved sounds apart.'),
            ('Listen again later', 'A completed, usable set selects **Personal**. Use **Hear latest** to check a sound. Choose **Redo** for one vowel or **Redo group** for the set. A replacement takes effect when you save its average.'),
        ), '**Exit calibration** keeps finished vowels and discards unfinished takes. Your own guide can reflect a habit you want to change, so compare with the French voice too.',
        ('map', 'settings')),
    'consonants': Topic('Try consonants and French R', 'Practice  /  Activities  /  Consonants',
        'Pick one tab and one word pair. Listen to the example first and change only one thing between recordings.', (
            ('Voicing   ·   fou and vous', 'Choose **/f/ and /v/**, then **Start microphone**. Hold f alone. Keep your lips in place and add a gentle buzz for v. Look for the strip to turn from orange to green. Stop and use **Replay last 4 s**.'),
            ('Aspiration   ·   pas, tas and cas', 'Click **Record 2 s**. Pause briefly and say one word. The gap between the lines shows the delay before the vowel begins. Repeat at the same pace with a gentler puff of air. Compare the two takes.'),
            ('Fricatives   ·   sous and chou', 'Start the microphone. Hold the s sound alone and click **Pin /s/**. Hold the ch sound in chou and click **Pin /ʃ/**. Compare the two curves. Pin either sound again to replace it.'),
            ('French R   ·   rue, Paris and mer', 'Choose a word and click **Hear word**. Let the tip of your tongue relax. Start the microphone, say the word once and stop. Use **Replay me**. **Compare** takes your recording to Pitch & rhythm.'),
        ), 'Vowels also make the voicing strip turn green. Listen to the consonant on its own first. These displays are practice aids and do not change your score.',
        ('links', 'rhythm')),
    'links': Topic('Link words in a phrase', 'Practice  /  Activities  /  Connected speech',
        'In les | enfants, the bar marks the spot to listen to. Say the phrase smoothly through that spot without pausing.', (
            ('Listen for a new sound', 'Choose **Liaison & enchaînement**, then **Guided practice**. Click **Hear phrase**. In **les enfants**, the usually silent s in les sounds like z before enfants. That link is called liaison.'),
            ('Compare four kinds of links', 'In **les enfants** the z is required. In **pas encore** it is optional. In **et elle**, leave the t silent. In **avec elle**, the k sound is already there and carries into elle. This last kind of link is called enchaînement.'),
            ('Listen for a shorter form', 'Switch to **Schwa & reductions**. Try **Hear full** and **Try reduced**. In **samedi**, the middle vowel can disappear, giving **sam’di**. Keep the usual spelling when you write.'),
            ('Test your ear', 'Choose **Mixed quiz**. For links, name the rule at the bar. For reductions, match the shortened sounds to the full phrase. Use **Retry missed** for another pass. The quiz score lasts for this session.'),
        ), 'Choose **Shadow phrase** to repeat a line in Pitch & rhythm. A computer voice may sound more formal than a person, especially with shortened words.',
        ('consonants', 'rhythm')),
    'rhythm': Topic('Match the speaker’s rhythm', 'Practice  /  Activities  /  Pitch & rhythm',
        'Shadowing means listening to a short phrase and copying its timing and tune. Try a question you might actually ask.', (
            ('Get an example', 'Type **Vous avez réservé une chambre ?** On a supported Mac, choose **Generate reference**. You can also use **Open WAV** beside **Reference** or **Record** a speaker saying the line.'),
            ('Record your turn', 'Beside **My voice**, choose **Record**. Say the same sentence, then click **Stop**. Choose **Reference → Me** to hear both in order. Did your voice rise or fall in the same places?'),
            ('Read the two lines', 'Blue shows the reference and orange shows your voice. Compare the shapes. With **Align sentence lengths** checked, both lines fit the same width. Uncheck it to compare the time each person took.'),
            ('Repeat a short passage', 'Drag across the chart to select the last few words. Try **75%**, turn on **Loop** and play the comparison. Choose **Stop playback**, then **Whole sentence** to hear the full line again at **100%**.'),
        ), 'A selection covers the same part of each recording by time. If the two clips start on different words, widen the selection. Closing the window clears the recordings.',
        ('links', 'daily')),
    'daily': Topic('Plan a daily session', 'Practice  /  Practice library',
        'Choose a routine for variety, a workout for vowels or Weak spots for a short review. All three start in the left sidebar.', (
            ('Daily routine for a little of everything', 'Pick **10**, **20** or **30** minutes. Check the activities you want. For a first session try **Vowel warm-up** and **Adaptive minimal pairs**. Choose **Start routine** and start each step when ready.'),
            ('Finish each step', 'The timer is a guide. Finish speaking, then choose **Finish activity** to count the time. **Skip activity** or closing an activity adds no time. Answers already scored still count.'),
            ('Daily workout for vowel practice', 'On a **Listen** turn, choose the word you hear. On a **Speak** turn, record only the vowel. Choose **Next** after a clear answer. The final questions hide some clues. **End workout** stops early.'),
            ('Weak spots for a quick review', 'Try eight listening and speaking prompts based on earlier attempts. At first Voyelles samples different pairs. Later it returns to the ones that gave you trouble.'),
        ), 'Only completed steps in **Daily routine** count toward the routine streak. Open **Progress**, then **Routine**, to see your week.',
        ('progress', 'live')),
    'progress': Topic('Make sense of Progress', 'Progress',
        'Which two sounds would be worth practicing together next time? Look for a pair you often mix up.', (
            ('Summary', 'Look under **Closest misses**. If a row for **/y/** shows **/u/ × 3**, three first tries came closer to the vowel in tout. Choose the /y/ and /u/ drill next. **Review words** revisits vocabulary due for practice.'),
            ('Vowel clouds', 'Choose a pair and guide. Each dot has the color of the sound you were asked to make. The crosses show the middle of each group. Look for the two groups to grow more distinct over several days.'),
            ('Confusion matrix', 'Pick **Listening** or **Speaking**. Read across a row from the requested sound to what you chose or what the app heard. Hover over a number to see its share of the row. A dash means no attempts yet.'),
            ('Routine', 'Check the last seven days of completed activities. Listening and speaking have separate results. You might hear a difference long before you can make it reliably.'),
        ), 'You can visit **Progress** in the middle of a guided drill and return to the same round. Free practice, calibration and Live targets do not add scores.',
        ('daily', 'pairs')),
    'fix': Topic('When something goes wrong', 'Practice  /  Audio or Settings',
        'Start with the symptom you notice. Change one thing, then repeat the same test before trying anything else.', (
            ('I hear myself but the French voice is silent', 'Use **Audio** and **Test voice**. Check the computer’s default speaker as well as the output in Voyelles. In **Free practice**, open **Settings** and choose an available French voice. Reopen the app after installing a voice.'),
            ('The microphone is silent or the sound breaks up', 'Allow microphone access for the app that launched Voyelles, such as Terminal. Reconnect your headset, reopen **Audio** and try **System default**. Use **Test mic** and **Play test**. Aim for green.'),
            ('There is no dot, or it keeps jumping', 'Choose **Free practice** and **Vowel** under **Listen to**. Hold one vowel for a second in a quiet room. Leave out consonants. Whole words, phrases and nasal repetitions are for listening back.'),
            ('I cannot answer a listening question', 'Click **Hear target** or **Retry target**. If you still hear nothing, skip the question where possible. A failed playback can leave answer buttons unavailable.'),
            ('The word list is empty', 'Clear the filters in **Minimal pairs**. If no pack is loaded, choose **Open pack** and select **pronunciation_pack.db** in the data folder. The tu / tout lesson still works without it.'),
        ), 'If progress seems to have disappeared, check the **Local profile** shown in Settings before making new recordings.',
        ('audio', 'settings')),
    'settings': Topic('Settings and backups', 'Practice  /  Settings',
        'The guide on the map and the voice you hear are two different choices. You can change either one.', (
            ('Choose a voice', 'From **Free practice**, open **Settings** to try an available French voice for this session. For a recorded example, choose a prompt and use **Choose WAV** in Settings. **Use voice** switches back.'),
            ('Simplify the map', 'Choose **Guide** above the map to set the comparison. In **Settings**, hide outlines you do not need. Hiding one leaves scoring unchanged. **Show guide** brings back a hidden comparison. **Past attempts** adds purple rings for recent scored tries.'),
            ('Know what you keep', 'Your scores and saved calibration recordings stay on this computer. Ordinary practice recordings disappear. **Clear vowel** in Calibration removes saved examples of the selected vowel after confirmation.'),
            ('Back up your progress', 'Find **Local profile** in Settings. Note the location, close Voyelles and copy that file to a private folder. It contains unencrypted voice recordings. The vocabulary pack holds the exercises, so it cannot restore your scores.'),
        ), 'For help moving to another computer, open the **Installation guide** in Help. Help and Settings both show the Git revision and commit time when available.',
        ('calibrate', 'fix')),
    'keys': Topic('Keyboard shortcuts', 'Main window',
        'Hold **Command** on Mac or **Ctrl** on Ubuntu and Windows while pressing a key listed below. Use **F1** on its own for Help.', (
            ('1, 2, 3', 'Switch to **Practice**, **Calibration** or **Progress**, in that order.'),
            ('D', 'Open **Audio** to test the microphone and speakers.'),
            ('T', 'Start or restart the **tu / tout** lesson.'),
            ('R', 'Hear the assigned target again.'),
            ('E', 'Record a take or try again.'),
            ('M', 'Replay your own recording.'),
            ('S', 'Accept a take or save it in **Calibration**.'),
            ('N', 'Move on when **Next** is available.'),
            ('K', 'Skip the current item. Check the discard count in Calibration.'),
        ), 'In a workout or nasal listening quiz, press **1**, **2** or **3** alone to choose an answer. Shortcuts work when the matching control is available. On some Macs, hold **Fn** to reach **F1**.',
        ('start', 'lesson')),
}

PAGE = {key: number for number, key in enumerate(
    (key for group in CHAPTERS.values() for key in group), start=3)}
