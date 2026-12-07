# King Solomon · Project Journal: עדכוני משקיעים חודשיים

מערכת סטטית למודולים חוזרים. בכל חודש מתחלפים רק התוכן והמדיה, והעיצוב נשאר כפי שהוא.

| נתיב | מה יש בו |
|---|---|
| `editions/<MMYYYY>/edition.json` | **מקור התוכן היחיד** של הגיליון: טקסטים, KPI, גרפים, גלריה, ניוזלטר |
| `editions/<MMYYYY>/source/` | מדיה מקורית: photos/, video/, renders/, copy/ |
| `templates/` | עמוד (`page.html.j2`), ניוזלטר (`newsletter.html.j2` + `.txt`) וארכיון (`index.html.j2`) |
| `static/journal.css` / `journal.js` | מערכת העיצוב והאינטראקציה, משותפות לכל הגיליונות |
| `deploy/htaccess-journal.conf` | בלוק שמוסיפים ל־`.htaccess` הקיים בשרת |
| `dist/site/` | **חבילת ההעלאה לשרת**: תוכן docroot של `updates.sivaninvestgroup.com` |
| `dist/resend/` | HTML וטקסט לניוזלטר, תבנית Resend עם משתנים, קובץ משתנים והודעת WhatsApp |

## בנייה
```bash
pip install jinja2 pillow markupsafe   # ffmpeg נדרש להמרת וידאו (faststart)
python3 build.py                       # בונה את כל הגיליונות + ארכיון + sitemap
```

## עדכון חודשי (כ־30 דקות)
1. משכפלים את `editions/122026` לתיקייה חדשה, למשל `editions/012027`.
2. מחליפים את המדיה ב־`source/photos` (שמות `site-NN.jpg`), `source/video` ו־`source/renders`.
3. עורכים את `edition.json`:
   - `slug`, `edition`, `dateAsOf`.
   - טקסטים, KPI ו־`scheduleChart`.
   - `gallery.filters`: תאריכי הצילום.
   - `milestones` ו־`email`.
   - כל חריגה מהתוכן המאושר נרשמת במערך `_changes`.
4. `python3 build.py`, ואז בדיקה מקומית: `cd dist/site && python3 -m http.server`.
5. מעלים לשרת את `dist/site/<slug>/`, את `dist/site/_shared/`, את `index.html` ואת `sitemap.xml`.
6. מייל בדיקה לבעלים בלבד. **שליחה לקבוצה רק אחרי אישור מפורש.**

## פריסה (חד־פעמי)
1. **DNS** (Cloudflare):
   - `A updates` → IP של שרת ה־cPanel.
   - `CNAME www.updates` → `updates.sivaninvestgroup.com`.
   - שתי הרשומות במצב **DNS only** (ענן אפור). Universal SSL של Cloudflare לא מכסה שם ברמה שלישית כמו `www.updates`.
2. **SSL**: ב־cPanel מריצים AutoSSL לשני השמות. חלופה: Cloudflare Advanced Certificate.
3. **העלאה**: את תוכן `dist/site/` מעלים ל־`public_html/updates.sivaninvestgroup.com/`. את הקבצים הקיימים (`.well-known`, `.user.ini`, `php.ini`) לא מוחקים.
4. **.htaccess**: מוסיפים את `deploy/htaccess-journal.conf` **בסוף** הקובץ הקיים.
5. בדיקה:
   - `https://www.updates.sivaninvestgroup.com/122026` מחזיר 200.
   - `/122026/` מפנה ל־`/122026`.
   - התמונות בניוזלטר נטענות מהדומיין.

## כללי תוכן (מתוך CLAUDE-MASTER)
- אין אחוז התקדמות כולל, אין הבטחת תשואה ואין טענת "התקן המחמיר ביותר".
- מועדי יעד מוצגים כתחזית ולא כהתחייבות.
- מצלמות האתר מוצגות כמתוכננות בלבד.
- הדמיות מסומנות "הדמיה אדריכלית". סרטונים אנכיים אינם רקע ל־hero.
- תמונות לפני/אחרי רק מאותה נקודת צילום.
