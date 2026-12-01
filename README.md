# Sound System

เว็บคุมเสียงสำหรับงานอีเวนต์ (ไฟล์เดียว `index.html` ไม่ต้อง build) มี 2 หน้า

- **Sound Effect**: ซาวด์เอฟเฟกต์ 24 ปุ่ม (กด 1 ครั้ง ดัง 1 ครั้งจบ, กดซ้ำเพื่อหยุด, คีย์ลัดแสดงบนปุ่ม) + ปุ่มทดสอบเสียง
- **Music**: เพลงหลัก Right Here Waiting / เพลงคริสต์มาสคลอ ๆ / เพลงสนุก ๆ คลอกิจกรรม / คิวร้องเพลง 1–6
  - เพลงคลอเป็นไฟล์ MP3 ปลอดลิขสิทธิ์ใน `audio/music/` เล่นได้ทันที ไม่มีโฆษณา
  - Right Here Waiting และคิวร้องเพลง: ใส่ไฟล์ MP3 จากเครื่อง (เก็บในเบราว์เซอร์) หรือเล่นผ่าน YouTube / เปิดใน YouTube
  - เสียงค่อย ๆ ดังขึ้น 1.5 วิทุกครั้งที่กดเล่น, หรี่เสียงอัตโนมัติเมื่อถึงครึ่งเพลง (เปิด/ปิดได้ทุกหมวด)
- แถบคุมด่วนทุกหน้า: เบาเสียงพูด −15 dB (T), ค่อย ๆ เงียบ 3 วิ (Esc), หยุดทั้งหมด (M), เสียงรวม

## เปิดใช้งาน
- ออนไลน์: เปิดลิงก์ GitHub Pages ของ repo นี้
- ในเครื่อง: ดับเบิลคลิก `start_sound_system.bat` (ต้องมี Python 3) แล้วเปิด `http://localhost:8765`
- โหลด/ตัดไฟล์เสียงใหม่: `python setup_audio.py` (ต้องมี ffmpeg สำหรับตัดไฟล์)
- เพลงส่วนตัวแบบออฟไลน์: วางไฟล์ใน `my-songs/originals/` (ชื่อ `right-here-waiting.*`, `queue-1-1.*` … `queue-6-2.*`)
  แล้วรัน `my-songs/prepare_my_songs.bat` — โฟลเดอร์ `my-songs/` อยู่ใน `.gitignore` ไม่ขึ้น GitHub
  และใช้ได้เฉพาะตอนเปิดผ่าน `start_sound_system.bat` (ใช้ `serve.py` ที่รองรับการกระโดดไปจุดเริ่มเพลง)

## เครดิตเสียงและเพลง
- ซาวด์เอฟเฟกต์ใน `audio/` และเพลง Christmas Piano, Christmas Music Box, Groovy and Funky Instrumental Beat,
  Upbeat Electronica, Electronic Beat, Deep Ambient Electronic Music ใน `audio/music/`
  มาจาก [Orange Free Sounds](https://orangefreesounds.com/) (ตัด/บีบไฟล์ด้วย ffmpeg)
  — บางไฟล์ใช้สัญญาอนุญาต CC BY-NC 4.0 (ห้ามใช้เชิงพาณิชย์) ตรวจสอบเงื่อนไขของแต่ละไฟล์ที่หน้าเว็บต้นทาง
- "Jingle Bells", "Jingle Bells 3", "We Wish You", "Corncob" — Kevin MacLeod ([incompetech.com](https://incompetech.com))
  Licensed under [Creative Commons: By Attribution 4.0](https://creativecommons.org/licenses/by/4.0/)
- เพลงมีลิขสิทธิ์ (Right Here Waiting และเพลงคาราโอเกะ) ไม่ได้เก็บไว้ใน repo นี้ เล่นผ่าน YouTube หรือไฟล์ที่ผู้ใช้เลือกจากเครื่องเท่านั้น
