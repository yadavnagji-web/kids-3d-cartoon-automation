# 3D Kids Cartoon YouTube Automation

यह प्रोजेक्ट YouTube पर बच्चों की 3D कार्टून कहानियाँ (Moral Stories) ऑटोमैटिक बनाने और YouTube Data API v3 की डेली कोटा लिमिट (10,000 units/day → लगभग 5 वीडियो/दिन) के अंदर अपलोड करने के लिए बनाया गया है।

## फीचर्स (Features)
1. **Viral Trend Finder (`src/trend_finder.py`)**: YouTube Data API v3 से आपके निश में वायरल वीडियो ढूँढता है और पहले से प्रोसेस किए गए वीडियो को दोहराने से रोकता है।
2. **Quota Manager (`src/quota_manager.py`)**: SQLite डेटाबेस में रोज़ाना के YouTube API कोटा (10,000 units/day) को ट्रैक करता है और बताता है कि आज कितने वीडियो बन और अपलोड हो सकते हैं।
3. **Original Story & SEO (`src/story_generator.py`)**: Gemini AI से वायरल टॉपिक से प्रेरित बिल्कुल नई कहानी, कैरेक्टर विवरण, टाइटल, डिस्क्रिप्शन और टैग्स तैयार करता है।
4. **Voiceover (`src/voice_generator.py`)**: मुफ़्त `edge-tts` (डिफ़ॉल्ट), ElevenLabs या OpenAI TTS से सीन-दर-सीन वॉइसओवर बनाता है।
5. **3D Visuals & FFmpeg Assembly (`src/visual_generator.py`, `src/video_assembler.py`)**: Gemini Imagen या लोकल 3D-स्टाइल रेंडरर से सीन बनाकर FFmpeg के ज़रिए Ken Burns मोशन, सबटाइटल्स और थंबनेल के साथ फाइनल `.mp4` तैयार करता है।
6. **YouTube Auto-Uploader (`src/youtube_uploader.py`)**: OAuth 2.0 से `Made for Kids` और `Synthetic Media` फ्लैग के साथ वीडियो व थंबनेल अपलोड करता है।

## सेटअप (Setup)
1. `.env.example` की कॉपी बनाकर `.env` नाम दें और अपनी API Keys (`YOUTUBE_API_KEY`, `GEMINI_API_KEY`) डालें।
2. `client_secrets.json` प्रोजेक्ट फोल्डर में रखें।
3. एक बार YouTube OAuth लॉगिन करें:
   ```powershell
   .\.venv\Scripts\python.exe main.py --auth-only
   ```

## चलाने के कमांड (Usage)
- **टेस्ट / Dry Run (बिना YouTube पर अपलोड किए पूरा वीडियो बनाएं):**
  ```powershell
  .\.venv\Scripts\python.exe main.py --mode once --dry-run
  ```
- **रोज़ाना की पूरी YouTube API लिमिट तक वीडियो बनाकर अपलोड करें:**
  ```powershell
  .\.venv\Scripts\python.exe main.py --mode daily-quota
  ```
