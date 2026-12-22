"""DEMO=on: a JobRat anyone can try. Each visitor gets a copy of made-up data that nobody else sees and that is deleted when they stop using it.
There are no accounts, and nothing here outlives a restart."""
import datetime as dt, os, secrets, shutil, threading, time

from login import Denied, digest

COOKIE = "jobrat_demo"
IDLE, SPARE = 2 * 3600, 600  # seconds without use before a copy goes; when the demo is full, before it may be taken for someone new
MOST, PER_HOUR = 200, 10     # copies at once; new ones for one address in an hour
CHANGES = {"jobs", "stages", "questions", "snippets", "companies", "me", "import"}


def allowed(method, p):
    """What a visitor may do: change their own copy. Not keys, connected apps or services, nor anything that makes this server visit an address."""
    if method == "GET":
        return p[:1] not in (["account"], ["export"]) and p[2:3] != ["pdf"] and p != ["integrations", "reactive-resume", "resumes"]
    if p[:1] == ["cvs"]:
        return method == "PATCH" and len(p) == 2
    return bool(p) and p[0] in CHANGES


class Demo:
    def __init__(self, server, data, users):
        self.s, self.users, self.seed = server, users, os.path.join(data, "demo.db")
        self.lock, self.seen, self.new, self.day = threading.Lock(), {}, {}, None  # seen: {hash of the cookie: [account, last used]}
        os.makedirs(users, exist_ok=True)
        for old in os.listdir(users):  # copies from before a restart: nobody can open them again
            shutil.rmtree(os.path.join(users, old), ignore_errors=True)
        self._sow()

    def _sow(self):
        """The data every copy starts from. Made again each day, so that "tomorrow" stays tomorrow."""
        uid, new = "seed-" + secrets.token_hex(4), self.seed + ".new"
        if os.path.exists(new):
            os.remove(new)
        with self.s.user_ctx(uid):
            self.s.tx(lambda: fill(self.s))
            self.s.db.execute("VACUUM INTO ?", (new,))
        os.replace(new, self.seed)
        self.s._user_pool.forget(uid)
        self.day = dt.date.today()

    def user(self, token):
        with self.lock:
            got = self.seen.get(digest(token)) if token else None
            if not got:
                return None
            got[1] = time.time()
            return {"id": got[0], "email": "you@example.com"}

    def start(self, ip):
        t = time.time()
        with self.lock:
            self.new = {k: v for k, v in ((k, [x for x in v if x > t - 3600]) for k, v in self.new.items()) if v}
            if len(self.new.get(ip, ())) >= PER_HOUR:
                raise Denied("You opened the demo many times. Try again in an hour", 429)
            if len(self.seen) >= MOST:
                old = min(self.seen, key=lambda k: self.seen[k][1])
                if self.seen[old][1] > t - SPARE:
                    raise Denied("The demo is full right now. Try again in a few minutes", 503)
                self.s._user_pool.forget(self.seen.pop(old)[0])
            self.new.setdefault(ip, []).append(t)
            uid, token = "demo-" + secrets.token_hex(8), secrets.token_urlsafe(32)
            os.makedirs(os.path.join(self.users, uid))
            shutil.copyfile(self.seed, os.path.join(self.users, uid, "jobs.db"))
            self.seen[digest(token)] = [uid, t]
        return token

    def tidy(self):
        with self.lock:
            for k in [k for k, (_, used) in self.seen.items() if used < time.time() - IDLE]:
                self.s._user_pool.forget(self.seen.pop(k)[0])
            if self.day != dt.date.today():
                self._sow()

    def logos(self):
        """Fetches the logos of the companies below, and no others: a company a visitor adds shows its first letter."""
        uid = "logos-" + secrets.token_hex(4)
        try:
            with self.s.user_ctx(uid):
                self.s.tx(lambda: fill(self.s))
                for name in COMPANIES:
                    self.s.company_logo(name)
        except Exception as e:
            print(f"demo logos: {type(e).__name__}: {e}", flush=True)
        self.s._user_pool.forget(uid)

    def loop(self):
        self.logos()
        while True:
            time.sleep(60)
            try:
                self.tidy()
            except Exception as e:
                print(f"demo: {type(e).__name__}: {e}", flush=True)


# The companies are real, so that the demo looks like daily use; the jobs, dates and notes are made up. Keep the notes harmless: they are about real companies.
# Days are counted back from today.
# title, company, status, days since applying, route, cv, source, place, workplace, pay, stages: (days from now, hour, type, outcome, format, notes)
JOBS = [
    ("Data Analyst", "Stripe", "interview", 12, "direct", "data", "Company site", "Dublin", "HYBRID", "€55k to €65k",
     [(-6, 11, "Phone screen", "passed", "Phone", "Talked through the dashboard project. They liked the before and after numbers."), (1, 10, "Technical interview", "pending", "Video call", "SQL exercise, then questions about past work. Bring the churn example.")]),
    ("Support Engineer", "Intercom", "interview", 17, "referral", "support", "Referral", "Remote, Ireland", "REMOTE", "€48k",
     [(-9, 14, "Phone screen", "passed", "Phone", "Asked about shift work and on-call."), (4, 15, "Panel interview", "pending", "Video call", "Three people. Prepare one example of a hard customer.")]),
    ("Product Analyst", "HubSpot", "offer", 34, "direct", "data", "Company site", "Cork", "HYBRID", "€60k",
     [(-27, 10, "Phone screen", "passed", "Phone", "Short and friendly."), (-19, 13, "Case study", "passed", "Video call", "Funnel analysis with a made-up shop."), (-11, 11, "Final interview", "passed", "On site", "Met the team.")]),
    ("Operations Analyst", "Heura", "applied", 3, "direct", "data", "Company site", "Galway", "ONSITE", "€45k to €50k", []),
    ("Reporting Analyst", "Octopus Energy", "applied", 5, "easy-apply", "data", "LinkedIn", "Dublin", "HYBRID", None, []),
    ("Customer Success Specialist", "Canva", "applied", 8, "easy-apply", "support", "LinkedIn", "Remote, EU", "REMOTE", "€42k", []),
    ("Junior Data Engineer", "Ryanair", "applied", 23, "agency", "data", "Indeed", "Limerick", "HYBRID", "€50k", []),
    ("Technical Support Lead", "Shopify", "applied", 41, "direct", "support", "Company site", "Dublin", "ONSITE", None, []),
    ("Business Analyst", "Dropbox", "applied", 76, "easy-apply", "general", "LinkedIn", "Belfast", "ONSITE", None, []),
    ("Insights Analyst", "Spotify", "applied", 118, "easy-apply", "general", "LinkedIn", "Remote, Ireland", "REMOTE", None, []),
    ("Data Quality Analyst", "Revolut", "rejected", 52, "direct", "data", "Company site", "Dublin", "HYBRID", "€47k", []),
    ("Service Desk Analyst", "Zendesk", "rejected", 92, "easy-apply", "support", "Indeed", "Cork", "ONSITE", None, []),
    ("Marketing Analyst", "Airbnb", "rejected", 135, "easy-apply", "general", "LinkedIn", "Dublin", "ONSITE", None, []),
    ("Product Support Engineer", "GitLab", "rejected", 185, "agency", "support", "Indeed", "Remote, EU", "REMOTE", "€46k", []),
    ("Finance Analyst", "Wise", "withdrawn", 160, "agency", "general", "Indeed", "Dublin", "ONSITE", "€40k", []),
    ("BI Developer", "Notion", "applied", 315, "direct", "data", "Company site", "Galway", "REMOTE", "€58k", []),
    ("Insights Analyst", "Miro", "applied", 9, "direct", "data", "Company site", "Remote, EU", "REMOTE", "€54k", []),
    ("Support Specialist", "Strava", "applied", 1, "direct", "support", "Company site", "Dublin", "HYBRID", "€44k", []),
    ("Data Analyst", "Vinted", "applied", 2, "easy-apply", "data", "LinkedIn", "Remote, EU", "REMOTE", "€50k", []),
    ("Risk Analyst", "Monzo", "applied", 15, "direct", "data", "Company site", "Remote, Ireland", "REMOTE", "€56k", []),
    ("Community Analyst", "Reddit", "applied", 30, "referral", "general", "Referral", "Dublin", "HYBRID", None, []),
    ("Technical Support Engineer", "Cloudflare", "applied", 58, "agency", "support", "Indeed", "Dublin", "HYBRID", "€52k", []),
    ("Junior Analyst", "Ecosia", "rejected", 230, "direct", "general", "Company site", "Remote, EU", "REMOTE", "€43k", []),
    ("Operations Analyst", "Klarna", "rejected", 255, "easy-apply", "general", "LinkedIn", "Dublin", "HYBRID", None, []),
    ("Support Engineer", "Atlassian", "rejected", 290, "direct", "support", "Company site", "Remote, Ireland", "REMOTE", "€55k", []),
    ("Music Data Analyst", "SoundCloud", "applied", 345, "direct", "data", "Company site", "Remote, EU", "REMOTE", None, []),
    ("Data Analyst", "Figma", "new", None, "direct", "data", "Company site", "Dublin", "HYBRID", "€52k to €60k", []),
    ("Customer Support Engineer", "Mozilla", "draft", None, "direct", "support", "Company site", "Remote, Ireland", "REMOTE", "€45k", []),
]
# More from earlier in the year. In all, 3 of 60 applications reach an interview: 5%, about what people see.
MORE = [
    ("Analytics Engineer", "Spotify", "rejected", 352, "direct", "data"), ("Support Analyst", "Zendesk", "applied", 338, "easy-apply", "support"),
    ("Customer Support Specialist", "Wise", "rejected", 322, "direct", "support"), ("Pricing Analyst", "Ryanair", "applied", 306, "agency", "data"),
    ("Data Analyst", "Klarna", "rejected", 296, "easy-apply", "data"), ("Support Engineer", "Dropbox", "applied", 283, "easy-apply", "support"), ("Business Analyst", "Revolut", "rejected", 270, "direct", "general"),
    ("Reporting Analyst", "Monzo", "applied", 262, "direct", "data"), ("Product Analyst", "Canva", "rejected", 248, "easy-apply", "data"), ("Support Specialist", "Shopify", "applied", 238, "direct", "support"),
    ("Growth Analyst", "Reddit", "rejected", 224, "direct", "general"), ("Technical Support Engineer", "GitLab", "applied", 216, "direct", "support"), ("Operations Analyst", "Vinted", "rejected", 208, "easy-apply", "general"),
    ("Data Analyst", "Airbnb", "rejected", 199, "easy-apply", "data"), ("Customer Support Engineer", "Intercom", "applied", 190, "direct", "support"), ("BI Analyst", "Octopus Energy", "withdrawn", 178, "easy-apply", "data"),
    ("Junior Data Analyst", "Strava", "applied", 170, "direct", "data"), ("Support Lead", "Atlassian", "rejected", 164, "direct", "support"), ("Insights Analyst", "Zendesk", "applied", 154, "easy-apply", "general"),
    ("Data Engineer", "Cloudflare", "rejected", 142, "agency", "data"), ("Payments Analyst", "Stripe", "rejected", 128, "direct", "data"), ("Community Support Specialist", "SoundCloud", "applied", 122, "direct", "support"),
    ("Research Analyst", "Miro", "applied", 110, "direct", "general"), ("Fraud Analyst", "Revolut", "rejected", 104, "agency", "data"), ("Technical Support Specialist", "Notion", "applied", 98, "direct", "support"),
    ("Data Analyst", "Dropbox", "rejected", 88, "easy-apply", "data"), ("Supply Analyst", "Beyond Meat", "applied", 84, "direct", "general"), ("Operations Analyst", "Wise", "rejected", 70, "agency", "general"), ("Support Engineer", "HubSpot", "applied", 66, "direct", "support"),
    ("Product Analyst", "Spotify", "applied", 48, "easy-apply", "data"), ("Data Quality Analyst", "Ecosia", "rejected", 44, "direct", "data"), ("Customer Insights Analyst", "Klarna", "applied", 38, "easy-apply", "general"), ("Support Analyst", "Canva", "rejected", 26, "easy-apply", "support"),
    ("Marketing Analyst", "Vinted", "applied", 19, "easy-apply", "general"),
]
SOURCE = {"direct": "Company site", "easy-apply": "LinkedIn", "agency": "Indeed"}
_first = {j[1]: j for j in reversed(JOBS)}
JOBS += [(title, company, status, ago, route, cv, SOURCE[route], *(_first[company][7:9] if company in _first else ("Dublin", "HYBRID")), None, []) for title, company, status, ago, route, cv in MORE]
AD = """{company} is hiring: {title}, {place}.

What you will do
- Look after the day-to-day work of the team and keep it accurate
- Explain what you find to people who don't work with data or software
- Suggest better ways of doing things, and try them out

What we look for
- Two or more years in a similar job
- Clear writing, and care with details
- Good SQL or spreadsheet skills

What you get
- 25 days of holiday and a pension
- A budget for courses

This ad was made up for the JobRat demo. {company} did not write it and is not connected to JobRat."""
# industry, head office, what it does, website (its icon is the logo)
COMPANIES = {
    "Stripe": ("Payments", "San Francisco", "Payment software for online businesses.", "stripe.com"),
    "Intercom": ("Software", "San Francisco", "Customer service software.", "intercom.com"),
    "HubSpot": ("Software", "Cambridge, US", "Marketing and sales software.", "hubspot.com"),
    "Heura": ("Food", "Barcelona", "Plant-based food.", "heurafoods.com"),
    "Beyond Meat": ("Food", "El Segundo", "Plant-based burgers and sausages.", "beyondmeat.com"),
    "Octopus Energy": ("Energy", "London", "Supplies electricity and gas to homes.", "octopus.energy"),
    "Canva": ("Design", "Sydney", "Online design tool.", "canva.com"),
    "Ryanair": ("Airline", "Dublin", "Low-cost airline.", "ryanair.com"),
    "Shopify": ("Retail", "Ottawa", "Software for running online shops.", "shopify.com"),
    "Dropbox": ("Software", "San Francisco", "File storage and sharing.", "dropbox.com"),
    "Spotify": ("Music", "Stockholm", "Music and podcast streaming.", "spotify.com"),
    "Revolut": ("Banking", "London", "Banking app.", "revolut.com"),
    "Zendesk": ("Software", "San Francisco", "Customer service software.", "zendesk.com"),
    "Airbnb": ("Travel", "San Francisco", "Short stays in people's homes.", "airbnb.com"),
    "GitLab": ("Software", "Remote", "Tools for building software.", "gitlab.com"),
    "Wise": ("Payments", "London", "International money transfers.", "wise.com"),
    "Notion": ("Software", "San Francisco", "Notes and documents for teams.", "notion.so"),
    "Figma": ("Design", "San Francisco", "Online design tool for teams.", "figma.com"),
    "Miro": ("Design", "Amsterdam", "Online whiteboard for teams.", "miro.com"),
    "Strava": ("Sport", "San Francisco", "App for tracking runs and rides.", "strava.com"),
    "Vinted": ("Retail", "Vilnius", "Marketplace for second-hand clothes.", "vinted.com"),
    "Monzo": ("Banking", "London", "Banking app.", "monzo.com"),
    "Reddit": ("Media", "San Francisco", "Online communities.", "reddit.com"),
    "Cloudflare": ("Software", "San Francisco", "Speeds up and protects websites.", "cloudflare.com"),
    "Ecosia": ("Software", "Berlin", "Search engine that plants trees.", "ecosia.org"),
    "Klarna": ("Payments", "Stockholm", "Pay later service for online shops.", "klarna.com"),
    "Atlassian": ("Software", "Sydney", "Makes Jira and Trello.", "atlassian.com"),
    "SoundCloud": ("Music", "Berlin", "Music streaming and sharing.", "soundcloud.com"),
    "Mozilla": ("Software", "San Francisco", "Makes the Firefox browser.", "mozilla.org"),
}
# One made-up person: three years in customer support, then two as a reporting analyst at a wholesaler.
QUESTIONS = [  # competency questions: the situation, what they did, what came of it
    ("Tell me about a time you solved a problem nobody had asked you to solve", "In support, one caller in five couldn't find their invoice. We answered each one and moved on. I kept a tally for a month, so that I had numbers and not just a feeling, and took it to the web team with three recordings of real calls. They moved the invoice link to the account page. Those calls fell by about half in the first month, and the team got back roughly a day a week.", ["problem solving"], "Intercom"),
    ("Describe a time you improved a process", "Our monthly sales report took me two days of copying between spreadsheets, and mistakes crept in. I wrote down every step and saw that most of it was the same five lookups. I replaced those with one SQL query, ran the old and new versions side by side for two months, and fixed the differences. The report now takes two hours. I also wrote a one-page guide, and a colleague ran it while I was on holiday.", ["problem solving", "data"], "HubSpot"),
    ("Tell me about a time you explained something technical to someone who isn't technical", "Our sales team got twelve charts a month and didn't open them. My job was to get them using the numbers. I asked two of them what they needed to know on a Monday, and both said which customers had stopped ordering. I replaced the charts with one list, sorted by what each customer used to spend, and went through it with them in their meeting. In the first month they called 30 customers and 11 ordered again.", ["communication"], "Stripe"),
    ("Give me an example of when you persuaded someone to change their mind", "A colleague wanted to delete every customer with no order in two years, to tidy the database. I thought we would lose people who buy rarely but spend a lot. I didn't argue the point. I pulled the history, and 60 of those customers had come back after a longer gap than that. I suggested archiving the records, which gave him the short list he wanted. He agreed the same day, and nine of the archived customers have ordered since.", ["influencing"], "HubSpot"),
    ("Tell me about a mistake you made and what you did about it", "I sent out a sales report that counted returns as sales, so one region looked 8% better than it was. I saw it the next morning. I rang the sales manager before she used the figure, told her what I had got wrong, and sent a corrected copy within the hour. Then I added a check that compares my total with the finance system and stops the report if they differ. It has caught two problems since, both before anyone saw them.", ["ownership"], "Stripe"),
    ("Describe a time you had several deadlines at once", "Two reports were due on the same Friday, and that Wednesday a supplier's file arrived broken. I asked what each report was for. One was going to a board meeting and the other was sent every month out of habit. I rang the owner of the second and asked for Tuesday, and she said yes. I fixed the file on Thursday, sent the board report on Friday morning and the other on Monday, a day before I'd promised it.", ["planning"], "HubSpot"),
    ("Tell me about a time you dealt with a difficult customer", "A customer had been charged twice, had already called two of my colleagues, and wanted to cancel. I let him finish, then read the problem back to him so he knew I had it. I got the refund approved while he was still on the phone and gave him my name and a day when I would call. I rang two days later and the money had arrived. He kept his account, and I wrote up the steps so that the next double charge took one call.", ["customers"], "Intercom"),
    ("Tell me about a disagreement at work and how you handled it", "Sales and the warehouse gave different stock figures every month, and each thought the other was careless. I was the one who had to put a number in the report. I got one person from each side into a room for an hour and we went through ten orders together. It turned out that sales counted an order when it was placed and the warehouse when it left the building. We wrote down one definition, I changed the report to match, and it hasn't come up again.", ["teamwork"], "Stripe"),
    ("Give an example of when you had to learn something quickly", "When our analyst left, I was asked to take over her SQL reports, and I had never written SQL. I had four weeks before she went. I rebuilt one of her reports each week and asked her to pick holes in it, and I practised for an hour every evening. By the time she left I could run and fix all of them. Within three months I was writing new ones.", ["learning"], None),
    ("Describe a time you had to decide without all the information", "One Monday our sales figures were 20% down on the week before, an hour before the managers met. I couldn't tell yet whether sales had fallen or data was missing. I checked the number of orders by hour and saw nothing after four on Sunday, which pointed to a failed import. I told the managers to leave that figure out, said why, and promised an answer by noon. It was the import. The corrected figure was 2% down.", ["judgement", "data"], "Stripe"),
    ("Tell me about a time you found out what someone really needed", "Our warehouse manager asked me for a stock report with 40 columns. Before building it I sat with him for half an hour while he did his morning orders. He was making two decisions a day from all that. I gave him a list of the products to reorder, usually about eight, with the quantity for each. His morning ordering went from an hour to fifteen minutes, and he still uses the list.", ["customers", "data"], "HubSpot"),
    ("Tell me about a time you helped a colleague do better", "A new colleague in support was taking twice as long per call as the rest of us and was getting worried about it. I listened to a few of his calls with him. He knew the answers, but he was searching for them while the customer waited. We made a one-page sheet of the 15 questions that come up most, and I sat beside him for two afternoons. Within a month his calls were as short as everyone else's, and the sheet went to every new starter after him.", ["teamwork"], "Intercom"),
    ("Describe a time something you worked on didn't go to plan", "I spent a week on a report about late deliveries and presented it, and the manager said it answered the wrong question. She wanted to know which suppliers were late, and I had shown which weeks were. I redid it in two days. What I changed for good is that I now show a rough version on the second day, even when it's ugly. I haven't had to start again since.", ["ownership", "learning"], None),
    ("Give an example of when you checked your work and it mattered", "I was asked to send a price list to 1,400 customers. The file looked fine, but I always compare the row count with the source, and mine had 1,460. An import had run twice for one group, and 60 customers would have been sent two different prices. I removed the duplicates, had a colleague check a sample of 20, and sent it that afternoon, a few hours late. The import now refuses to run twice on the same day.", ["attention to detail", "data"], None),
]
LETTERS = [
    ("Opening: data roles", "I'm applying for the Data Analyst role I saw on your careers page. I'm a reporting analyst at a wholesaler, where I cut the monthly sales report from two days of copying to two hours. I'd like to do that kind of work full time.", ["opening", "data"]),
    ("Opening: support roles", "I'm applying for the Support Engineer role. I spent three years answering customers by phone and email, and the part I liked best was working out why something had broken so the next person didn't have to call.", ["opening", "support"]),
    ("Opening: someone referred me", "A former colleague who works on your support team told me about this role and thought it would suit me. We worked together for two years, so she has seen me deal with a full queue on a Monday morning.", ["opening"]),
    ("Example: saved time on a report", "Our monthly report used to take two days of copying between spreadsheets. I replaced the copying with one SQL query and wrote a one-page guide to go with it. It now takes two hours, and a colleague ran it without me while I was on holiday.", ["example", "data"]),
    ("Example: made data useful to sales", "The sales team got twelve charts a month and didn't open them. I asked what they needed to know on a Monday and gave them one list instead: customers who had stopped ordering. They called 30 in the first month, and 11 ordered again.", ["example", "data"]),
    ("Example: fixed the cause of repeat calls", "In support I kept a tally of why people called. One in five couldn't find their invoice. I showed the tally to the web team, they moved the link to the account page, and those calls fell by about half within a month.", ["example", "support"]),
    ("Example: working with other teams", "I sit between sales, the warehouse and finance, and they don't always mean the same thing by the same word. When their stock figures disagreed, I got one person from each into a room for an hour and we wrote down what counts as sold. The monthly argument about it stopped.", ["example"]),
    ("Why this company: I use the product", "I've logged my runs with Strava for four years, so I know the app as a customer. I also have opinions about the weekly summary, and I'd enjoy finding out from the data whether other runners share them.", ["why them"]),
    ("Why this company: something in the ad", "Your ad says analysts sit with the product team and see what happens to their work. In my current job I send a report and may hear weeks later whether anyone used it. I'd like to be there for the part that comes after.", ["why them"]),
    ("Gap: a tool I haven't used at work", "I haven't used Looker at work yet. I use Power BI every day and taught myself SQL in this job, and I was writing the team's reports with it within three months. I've started on Looker's free course so that I don't begin from nothing.", ["gap", "data"]),
    ("Gap: time away from work", "I took eight months off in 2023 to look after a parent. That's settled now, and I've been back at work full time since.", ["gap"]),
    ("Changing from support to data", "I moved from support into reporting because I wanted to know why the same complaints kept coming in. Three years on the phones still helps. When a number looks odd, I can usually guess what the customer was trying to do.", ["data"]),
    ("Working from home", "I've worked from home three days a week for two years. I write things down so nobody has to wait for me to be online, and I ring people when a message has gone back and forth more than twice.", ["example"]),
    ("Closing", "I'd be glad to talk through any of this, and I can show you the report I mentioned with the figures changed. I'm free most afternoons and could start four weeks after an offer. Thank you for reading.", ["closing"]),
]


def fill(s):
    now = dt.datetime.now(dt.timezone.utc)
    at = lambda days, hour=9: (now + dt.timedelta(days=days)).replace(hour=hour, minute=0, second=0).isoformat(timespec="seconds")
    ids = {}
    for title, company, status, ago, route, cv, source, place, work, pay, stages in JOBS:
        applied = None if ago is None else at(-ago)
        made = applied or at(-1)
        jid = s.create_job({"title": title, "company": company, "jobUrl": f"https://www.linkedin.com/jobs/{company.lower().replace(' ', '-')}-jobs" if route == "easy-apply" else None, "status": "applied" if ago is not None else status, "appliedDate": applied, "location": place, "workplace": work,
                                           "salary": pay, "source": source, "jobType": "FT", "tags": [f"route-{route}", f"cv-{cv}"], "description": AD.format(title=title, company=company, place=place)})
        ids.setdefault(company, jid)
        for days, hour, kind, outcome, how, notes in stages:
            s.add_stage(jid, kind, at(days, hour), notes, {"outcome": outcome, "format": how, "durationMins": 45})
        if ago is not None and status not in ("applied", "interview"):
            s.add_stage(jid, s.STATUS_LABEL[status], at(-max(1, ago - 20)))
        s.db.execute("UPDATE stages SET created_at=occurred_at, updated_at=occurred_at WHERE job_id=? AND occurred_at<?", (jid, s.now()))
        s.db.execute("UPDATE jobs SET status=?, created_at=?, updated_at=? WHERE id=?", (status, made, made, jid))
    for name, (industry, hq, about, site) in COMPANIES.items():
        s.update_company(name, {"industry": industry, "hq": hq, "description": about, "website": "https://" + site})
    for text, answer, tags, company in QUESTIONS:
        q = s.add_question({"question": text, "answer": answer, "tags": tags}, via="web")["questionId"]
        if company:
            s.db.execute("INSERT INTO job_questions VALUES(?,?)", (ids[company], q))
    for title, body, tags in LETTERS:
        s.add_snippet({"title": title, "body": body, "tags": tags}, via="web")
    for key, label, role in (("cv-data", "Data", "Data Analyst"), ("cv-support", "Support", "Support Engineer"), ("cv-general", "General", "Analyst")):
        s.update_cv(key, {"label": label, "target_role": role})
