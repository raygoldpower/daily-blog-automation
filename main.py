import os
import html as html_lib
import requests
import random
from datetime import datetime
import json
import re

ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "llama-3.3-70b-versatile")
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
UNSPLASH_ACCESS_KEY = os.environ.get("UNSPLASH_ACCESS_KEY", "")
PEXELS_API_KEY = os.environ.get("PEXELS_API_KEY", "")
PIXABAY_API_KEY = os.environ.get("PIXABAY_API_KEY", "")
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
TELEGRAM_BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "")
FACEBOOK_PAGE_ID = os.environ.get("FACEBOOK_PAGE_ID", "")
FACEBOOK_ACCESS_TOKEN = os.environ.get("FACEBOOK_ACCESS_TOKEN", "")
BLOG_ID = "4393162034375416055"

SPORT_EMOJI = {
    "Soccer": "⚽", "Basketball": "🏀", "Baseball": "⚾", "General": "🏆",
    "Muscle Science": "💪", "Rehab": "🩺", "Nutrition": "🥗", "Sports Psychology": "🧠",
    "Conditioning": "🔥", "Mobility": "🤸", "Physiology": "🫀", "Physical Therapy": "🏥",
    "Biomechanics": "⚙️", "Anatomy": "🦴", "Body Balance": "⚖️", "Sports Medicine": "🩻",
    "Cross-Sport": "🌐",
}

# Korean blog labels (the sport names in CHAINS/seeds stay English for logic).
SPORT_LABEL_KO = {
    "cross-sport": "교차 종목",
    "golf": "골프", "baseball": "야구", "tennis": "테니스", "volleyball": "배구",
    "badminton": "배드민턴", "swimming": "수영", "soccer": "축구", "basketball": "농구",
    "running": "달리기", "cycling": "사이클", "weightlifting": "역도", "desk work": "사무직",
}


def sport_label(name):
    key = (name or "").strip().lower()
    if not key:
        return ""
    if key in SPORT_LABEL_KO:
        return SPORT_LABEL_KO[key]
    return (name or "").strip().title()[:20]


# ---------------------------------------------------------------------------
# Cross-sport topic system
#
# Every topic links one shared movement / posture principle across two or more
# sports to the anatomy that pays for it, the injury it causes, and a short
# rehab plan.  "Chains" hold the shared science; "seeds" hold the sport pairing,
# the hook, and three concrete image search queries:
#   1) the problem scene, 2) the anatomy or movement, 3) the rehab exercise.
# Topics are never recycled: pick_topic() filters them against the live Blogger
# post list and used_topics.json, and asks the LLM for a brand-new topic once the
# seed pool runs out.
# ---------------------------------------------------------------------------

CHAINS = {
    "rotation": {
        "series": "Rotation Science",
        "principle": "Rotational sports load the mid-back and hips like a wound spring, then release that energy into the arms, the bat or the club.",
        "anatomy": "thoracic spine rotation, hip internal and external rotators, obliques",
        "injury": "lumbar facet irritation and rotator-cuff overload",
        "rehab": "open-book thoracic rotations, half-kneeling Pallof press, 90/90 hip switches",
        "terms": ["rotation", "thoracic", "spine", "hip", "oblique", "swing", "serve", "trunk"],
    },
    "overhead": {
        "series": "Overhead Science",
        "principle": "An arm only reaches overhead as freely as the shoulder blade and mid-back beneath it allow.",
        "anatomy": "scapular upward rotation, serratus anterior, lower trapezius, rotator cuff",
        "injury": "subacromial impingement and biceps tendon irritation",
        "rehab": "wall slides, banded serratus punches, prone Y-raises",
        "terms": ["overhead", "shoulder", "scapula", "rotator", "cuff", "impingement", "arm"],
    },
    "landing": {
        "series": "Landing Science",
        "principle": "Every jump ends in a landing, and the knee pays whenever the hips and ankles refuse to share the load.",
        "anatomy": "gluteus medius, hip adductors, ankle dorsiflexors, quadriceps",
        "injury": "ACL strain and patellofemoral pain",
        "rehab": "lateral band walks, split squats, drop landings with knee tracking",
        "terms": ["landing", "knee", "jump", "glute", "acl", "quad", "hip"],
    },
    "sprint": {
        "series": "Sprint Science",
        "principle": "Top speed is produced at the hip, which is exactly where the hamstring tears when the tissue is not ready for it.",
        "anatomy": "biceps femoris, gluteus maximus, adductor magnus",
        "injury": "hamstring strain and proximal hamstring tendon pain",
        "rehab": "Nordic hamstring curls, hip hinges, progressive sprint drills",
        "terms": ["sprint", "hamstring", "hip", "speed", "running", "thigh", "stride"],
    },
    "pushoff": {
        "series": "Calf and Achilles",
        "principle": "Every push-off rolls through the calf and Achilles, a spring that stiffens with each unsupported step.",
        "anatomy": "gastrocnemius, soleus, Achilles tendon, foot arch",
        "injury": "Achilles tendinopathy and plantar heel pain",
        "rehab": "slow heel raises, bent-knee soleus raises, calf stretches off a step",
        "terms": ["calf", "achilles", "ankle", "heel", "push", "foot"],
    },
    "cutting": {
        "series": "Change of Direction",
        "principle": "Stopping and cutting is a hip-and-ankle job; when either gives out, the groin or the ankle sprains.",
        "anatomy": "hip abductors and adductors, peroneals, gluteus medius",
        "injury": "groin strain and lateral ankle sprain",
        "rehab": "side shuffles, Copenhagen adductor drills, single-leg hop-and-stick",
        "terms": ["cut", "ankle", "groin", "adductor", "hip", "lunge", "sprain"],
    },
    "hinge": {
        "series": "Hip Hinge",
        "principle": "Bending from the hips protects the back; bending from the back is what overloads discs and spinal joints.",
        "anatomy": "gluteus maximus, hamstrings, lumbar erectors, deep core",
        "injury": "disc irritation and low-back strain",
        "rehab": "dowel hip hinges, Romanian deadlifts, cat-camel",
        "terms": ["hinge", "back", "hip", "deadlift", "spine", "glute", "posture"],
    },
    "bracing": {
        "series": "Breathing and Bracing",
        "principle": "Pressure management, not a visible six-pack, is what keeps the spine still under load.",
        "anatomy": "diaphragm, transversus abdominis, pelvic floor, multifidus",
        "injury": "rib-flare pain, low-back strain and leaking under load",
        "rehab": "90/90 breathing, dead bugs, suitcase carries",
        "terms": ["breathing", "core", "bracing", "diaphragm", "spine", "rib", "pressure"],
    },
    "elbow": {
        "series": "Elbow and Grip",
        "principle": "The elbow is the middleman: it fails when the shoulder and grip stop sharing the load.",
        "anatomy": "wrist extensors, forearm flexors, rotator cuff, scapular stabilizers",
        "injury": "tennis elbow, golfer's elbow and wrist tendinopathy",
        "rehab": "eccentric wrist extension, grip carries, banded scapular rows",
        "terms": ["elbow", "wrist", "grip", "forearm", "tendon", "tennis", "shoulder"],
    },
    "dorsiflexion": {
        "series": "Ankle Mobility",
        "principle": "A stiff ankle sends the knee inward and the heel up early, in every sport that runs, jumps or squats.",
        "anatomy": "soleus, gastrocnemius, ankle joint capsule, foot arch",
        "injury": "patellar tendon pain and Achilles overload",
        "rehab": "knee-to-wall ankle drills, heel-elevated squats, soleus stretches",
        "terms": ["ankle", "dorsiflexion", "knee", "calf", "squat", "heel"],
    },
    "balance": {
        "series": "Single-Leg Balance",
        "principle": "Balance is a skill stored in the ankle, the hip and the brain, and it fades when it is never trained.",
        "anatomy": "peroneals, gluteus medius, ankle proprioceptors",
        "injury": "recurrent ankle sprains and knee instability",
        "rehab": "single-leg balance reaches, eyes-closed balance, hop-and-stick",
        "terms": ["balance", "ankle", "sprain", "single", "leg", "stability", "knee"],
    },
    "neck": {
        "series": "Head and Neck",
        "principle": "Where the head goes, the neck and shoulder follow, whether the load is a barbell, a bike or a desk.",
        "anatomy": "deep neck flexors, upper trapezius, thoracic extensors",
        "injury": "neck strain, cervicogenic headache and referred shoulder pain",
        "rehab": "chin tucks, thoracic extension over a chair, prone Y-raises",
        "terms": ["neck", "head", "posture", "trapezius", "shoulder", "desk", "spine"],
    },
}

TOPIC_SEEDS = [
    # ---------------- rotation ----------------
    {
        "chain": "rotation",
        "title": "Golf and Baseball Both Blame the Lower Back. The Real Culprit Is Your Mid-Back",
        "keyword": "golf baseball thoracic rotation back pain",
        "sports": "golf and baseball",
        "focus": "the golf swing and the baseball swing both lose separation between hips and shoulders, so the lower back absorbs the rotation instead",
        "image_queries": ["golfer back pain swing", "thoracic spine anatomy muscles", "open book thoracic rotation exercise"],
    },
    {
        "chain": "rotation",
        "title": "Tennis Serves and Volleyball Spikes Break the Same Shoulder",
        "keyword": "tennis serve volleyball spike shoulder impingement",
        "sports": "tennis and volleyball",
        "focus": "both motions need shoulder external rotation plus upward rotation of the shoulder blade, and when the blade stops moving the front of the shoulder gets pinched",
        "image_queries": ["tennis serve shoulder", "shoulder rotator cuff anatomy", "band external rotation exercise"],
    },
    {
        "chain": "rotation",
        "title": "A Badminton Smash and a Fastball Live or Die on the Same Twenty Degrees",
        "keyword": "badminton smash baseball pitching shoulder rotation",
        "sports": "badminton and baseball",
        "focus": "the smash and the pitch both whip the arm through a small arc of shoulder external rotation built on trunk sequencing",
        "image_queries": ["badminton smash player", "shoulder joint anatomy", "banded shoulder throw exercise"],
    },
    {
        "chain": "rotation",
        "title": "Golfers and Lifters Both Need to Stop Rotation, Not Add More of It",
        "keyword": "anti rotation core golf weightlifting",
        "sports": "golf and weightlifting",
        "focus": "the golfer's back and the lifter's back both fail when the trunk cannot resist rotation while the hips move",
        "image_queries": ["golf swing core stability", "obliques torso anatomy", "pallof press exercise"],
    },
    # ---------------- overhead ----------------
    {
        "chain": "overhead",
        "title": "Two Overhead Athletes, One Stiff Shoulder Blade: Volleyball and Swimming",
        "keyword": "volleyball spike swimming freestyle shoulder mobility",
        "sports": "volleyball and swimming",
        "focus": "the spike and the freestyle pull both stall when the shoulder blade stops rotating upward with the arm",
        "image_queries": ["volleyball spike jump", "scapula shoulder blade anatomy", "wall slide shoulder exercise"],
    },
    {
        "chain": "overhead",
        "title": "Your Overhead Press Stalls Exactly Where Your Tennis Serve Hurts",
        "keyword": "overhead press tennis serve shoulder mobility",
        "sports": "weightlifting and tennis",
        "focus": "a rack position and a serve both demand full overhead reach, and both compensate through the lower back when the shoulder cannot get there",
        "image_queries": ["overhead press barbell", "shoulder range of motion anatomy", "serratus anterior wall slide"],
    },
    {
        "chain": "overhead",
        "title": "Badminton Clears and Pitching Both Start in the Mid-Back, Not the Arm",
        "keyword": "badminton clear baseball pitching thoracic extension",
        "sports": "badminton and baseball",
        "focus": "an overhead clear and a pitch both need thoracic extension before the arm can go up, so a rounded mid-back turns into shoulder pain",
        "image_queries": ["badminton overhead shot", "thoracic spine extension anatomy", "foam roller thoracic extension"],
    },
    # ---------------- landing ----------------
    {
        "chain": "landing",
        "title": "Basketball and Volleyball Knees Fail on the Way Down, Not the Way Up",
        "keyword": "basketball volleyball landing knee pain",
        "sports": "basketball and volleyball",
        "focus": "rebounding and blocking both end in a one-leg landing where the knee drifts inward if the glutes and ankle do not hold",
        "image_queries": ["basketball rebound landing", "gluteus medius hip anatomy", "lateral band walk exercise"],
    },
    {
        "chain": "landing",
        "title": "Soccer Headers and Badminton Lunges Share a Knee-Wrecking Habit",
        "keyword": "soccer header badminton lunge knee",
        "sports": "soccer and badminton",
        "focus": "the jump header and the deep lunge both load a bent knee that is already drifting toward the midline",
        "image_queries": ["soccer header jump", "knee joint anatomy cartilage", "split squat knee tracking exercise"],
    },
    {
        "chain": "landing",
        "title": "Trail Running Descents and Basketball Landings Hammer the Same Knee",
        "keyword": "trail running downhill basketball landing knee",
        "sports": "running and basketball",
        "focus": "downhill running and rebounding both turn gravity into a knee load that the quadriceps must absorb eccentrically",
        "image_queries": ["trail running downhill", "quadriceps muscle anatomy", "drop landing exercise"],
    },
    # ---------------- sprint ----------------
    {
        "chain": "sprint",
        "title": "Runners and Soccer Players Tear the Same Hamstring at Full Speed",
        "keyword": "running soccer hamstring strain sprint",
        "sports": "running and soccer",
        "focus": "the last stride before top speed stretches the hamstring while it is still contracting, and that is where the strain happens",
        "image_queries": ["sprinter running stride", "hamstring muscle anatomy thigh", "nordic hamstring curl exercise"],
    },
    {
        "chain": "sprint",
        "title": "The First Three Steps Are Where Baseball and Tennis Hamstrings Go",
        "keyword": "baseball baserunning tennis first step hamstring",
        "sports": "baseball and tennis",
        "focus": "a stolen base and a split-step recovery both explode out of a hip hinge, loading the hamstring before it warms up",
        "image_queries": ["baseball player running bases", "hamstring tendon anatomy", "hip hinge sprint drill"],
    },
    {
        "chain": "sprint",
        "title": "Basketball Fast Breaks and 100-Meter Starts Fail in the Same Place",
        "keyword": "basketball fast break sprint start hamstring",
        "sports": "basketball and running",
        "focus": "a fast break and a block start both ask for a long, aggressive first push the hamstring rarely trains for",
        "image_queries": ["basketball fast break dribble", "gluteus maximus anatomy", "sprint start drill"],
    },
    # ---------------- pushoff ----------------
    {
        "chain": "pushoff",
        "title": "Badminton Footwork and Long Runs Share the Same Achilles Risk",
        "keyword": "badminton footwork running achilles tendon",
        "sports": "badminton and running",
        "focus": "repeated push-offs with a nearly straight knee load the Achilles in the same narrow band in both sports",
        "image_queries": ["badminton footwork lunge", "achilles tendon anatomy calf", "slow heel raise exercise"],
    },
    {
        "chain": "pushoff",
        "title": "Volleyball Approach Jumps and Hill Sprints Load the Calf the Same Way",
        "keyword": "volleyball jump running calf strain",
        "sports": "volleyball and running",
        "focus": "the last two steps of a volleyball approach and a hill sprint both ask the calf to store and return energy at speed",
        "image_queries": ["volleyball approach jump", "calf muscle anatomy", "bent knee soleus raise"],
    },
    {
        "chain": "pushoff",
        "title": "The Split Step: Why Tennis and Sprinters Load the Calf Identically",
        "keyword": "tennis split step sprint calf Achilles",
        "sports": "tennis and running",
        "focus": "the split step and the sprint start both land on the forefoot and push off before the heel ever settles",
        "image_queries": ["tennis split step ready position", "foot arch anatomy", "calf stretch step exercise"],
    },
    # ---------------- cutting ----------------
    {
        "chain": "cutting",
        "title": "Soccer Cuts and Basketball Drives Sprain the Same Ankle",
        "keyword": "soccer cutting basketball ankle sprain",
        "sports": "soccer and basketball",
        "focus": "planting to cut and planting to drive both roll the ankle over the outside edge when the hip cannot control the leg",
        "image_queries": ["soccer player cutting direction", "ankle ligaments anatomy", "side shuffle exercise"],
    },
    {
        "chain": "cutting",
        "title": "Tennis and Badminton Groins Fail on the Same Push",
        "keyword": "tennis badminton groin strain adductor",
        "sports": "tennis and badminton",
        "focus": "the wide lateral lunge in both sports stretches the adductors while they are braking hard",
        "image_queries": ["tennis lateral lunge shot", "adductor muscle anatomy groin", "copenhagen adductor exercise"],
    },
    {
        "chain": "cutting",
        "title": "Base Stealing and a Soccer Turn Need the Same Hip Control",
        "keyword": "baseball baserunning soccer turn hip stability",
        "sports": "baseball and soccer",
        "focus": "an explosive first move and a sharp turn both depend on a hip that can hold the pelvis steady while the leg swings",
        "image_queries": ["baseball player stealing base", "hip stability anatomy", "single leg hop stick exercise"],
    },
    # ---------------- hinge ----------------
    {
        "chain": "hinge",
        "title": "The Deadlift and the Golf Address Position Ask the Same Thing of Your Back",
        "keyword": "deadlift golf setup hip hinge back pain",
        "sports": "weightlifting and golf",
        "focus": "a heavy pull and a golf setup both start from a hip hinge, and both punish a spine that rounds to get there",
        "image_queries": ["barbell deadlift setup", "hip hinge anatomy back muscles", "dowel hip hinge drill"],
    },
    {
        "chain": "hinge",
        "title": "Defensive Slides and Deadlifts Both Break When You Round Your Back",
        "keyword": "basketball defensive stance deadlift back",
        "sports": "basketball and weightlifting",
        "focus": "a low defensive stance and a heavy pull both need a long neutral spine held against gravity",
        "image_queries": ["basketball defensive stance", "lumbar spine anatomy", "romanian deadlift exercise"],
    },
    {
        "chain": "hinge",
        "title": "Cleaning a Barbell and Digging a Badminton Shot Use One Hip Hinge",
        "keyword": "weightlifting clean badminton low shot hip hinge",
        "sports": "weightlifting and badminton",
        "focus": "the bottom of a clean and a low net shot both come from hips pushed back, not from the lower back folding",
        "image_queries": ["barbell clean weightlifting", "gluteus maximus hamstring anatomy", "cat camel back exercise"],
    },
    # ---------------- bracing ----------------
    {
        "chain": "bracing",
        "title": "Holding Your Breath Wrong Wrecks Lifts and Swim Sets Alike",
        "keyword": "breathing squat swimming bracing core pressure",
        "sports": "weightlifting and swimming",
        "focus": "a heavy squat and a hard swim interval both need pressure managed against the spine instead of breath held in the chest",
        "image_queries": ["barbell squat weightlifting", "diaphragm core anatomy", "90 90 breathing exercise"],
    },
    {
        "chain": "bracing",
        "title": "Golfers and Runners Both Lose Power When They Breathe Upward",
        "keyword": "golf breathing running rib flare core",
        "sports": "golf and running",
        "focus": "a golf backswing and a hard run both push the ribs up and the pelvis forward when the diaphragm stops working as a brake",
        "image_queries": ["golfer breathing swing", "rib cage diaphragm anatomy", "dead bug core exercise"],
    },
    {
        "chain": "bracing",
        "title": "Climbing Out of the Saddle and Front Squats Need the Same Brace",
        "keyword": "cycling climbing front squat bracing core",
        "sports": "cycling and weightlifting",
        "focus": "a standing climb and a front squat both load a spine that has to stay stacked while the hips drive",
        "image_queries": ["cyclist climbing standing", "transversus abdominis anatomy", "suitcase carry exercise"],
    },
    # ---------------- elbow ----------------
    {
        "chain": "elbow",
        "title": "Tennis Elbow and Golfer's Elbow Are the Same Load Problem",
        "keyword": "tennis elbow golfer elbow forearm tendinopathy",
        "sports": "tennis and golf",
        "focus": "the backhand and the golf grip both overload a forearm that is already compensating for a quiet shoulder and trunk",
        "image_queries": ["tennis backhand grip", "forearm muscle anatomy elbow", "eccentric wrist extension exercise"],
    },
    {
        "chain": "elbow",
        "title": "Badminton Grip Pressure and Baseball Throws Wear the Same Elbow",
        "keyword": "badminton grip baseball throwing elbow pain",
        "sports": "badminton and baseball",
        "focus": "a tight grip and a hard throw both send force through an elbow that the shoulder failed to absorb",
        "image_queries": ["badminton racket grip", "elbow joint anatomy tendons", "grip carry exercise"],
    },
    {
        "chain": "elbow",
        "title": "Handlebar Grip and Front Rack Wrist Pain Share One Cause",
        "keyword": "cycling handlebar front rack wrist pain",
        "sports": "cycling and weightlifting",
        "focus": "both positions lock the wrist in extension and blame the forearm for a shoulder that cannot rotate",
        "image_queries": ["cyclist handlebar grip", "wrist anatomy tendons", "scapular row exercise band"],
    },
    # ---------------- dorsiflexion ----------------
    {
        "chain": "dorsiflexion",
        "title": "Squatters and Runners Hit the Same Wall: An Ankle That Will Not Bend",
        "keyword": "squat running ankle dorsiflexion knee",
        "sports": "weightlifting and running",
        "focus": "a deep squat and a running stride both need the knee to travel over the toes, which a stiff ankle refuses",
        "image_queries": ["barbell squat depth", "ankle joint anatomy", "knee to wall ankle drill"],
    },
    {
        "chain": "dorsiflexion",
        "title": "Tennis and Badminton Players Lose Their Knees to a Stiff Ankle",
        "keyword": "tennis badminton ankle mobility knee pain",
        "sports": "tennis and badminton",
        "focus": "lunging and split-stepping on a stiff ankle turns the knee inward on every wide ball",
        "image_queries": ["badminton lunging player", "calf soleus anatomy", "heel elevated squat exercise"],
    },
    {
        "chain": "dorsiflexion",
        "title": "Cycling Cleats and Volleyball Blocks Both Punish a Stiff Ankle",
        "keyword": "cycling cleat volleyball block ankle mobility",
        "sports": "cycling and volleyball",
        "focus": "a fixed cleat and a landing block both take the ankle's natural give away, so the knee takes it instead",
        "image_queries": ["cycling shoe cleat pedal", "ankle dorsiflexion anatomy", "soleus stretch wall exercise"],
    },
    # ---------------- balance ----------------
    {
        "chain": "balance",
        "title": "Soccer and Basketball Ankles Roll Because Balance Was Never Trained",
        "keyword": "soccer basketball ankle sprain balance training",
        "sports": "soccer and basketball",
        "focus": "both sports land on one leg in traffic, and the ankle only holds if the balance system has rehearsed it",
        "image_queries": ["soccer player balancing ball", "ankle proprioception anatomy", "single leg balance reach exercise"],
    },
    {
        "chain": "balance",
        "title": "Trail Runners and Tennis Players Share the Same Wobble",
        "keyword": "trail running tennis balance ankle stability",
        "sports": "running and tennis",
        "focus": "roots, rocks and wide balls all demand a fast one-leg correction that a stable ankle makes automatic",
        "image_queries": ["trail runner rocky path", "gluteus medius balance anatomy", "single leg hop stick exercise"],
    },
    {
        "chain": "balance",
        "title": "Volleyball Blocks and Badminton Lunges Need a One-Leg Brain",
        "keyword": "volleyball badminton single leg balance knee",
        "sports": "volleyball and badminton",
        "focus": "a block landing and a deep lunge both leave the body on one leg with no time to think",
        "image_queries": ["volleyball block net", "peroneal muscle anatomy ankle", "eyes closed balance exercise"],
    },
    # ---------------- neck ----------------
    {
        "chain": "neck",
        "title": "Cyclists and Swimmers Both Crank Their Necks Into Extension",
        "keyword": "cycling swimming neck pain posture",
        "sports": "cycling and swimming",
        "focus": "an aero position and a breathing turn both hold the neck in extension for minutes at a time, and the upper traps pay",
        "image_queries": ["cyclist aero position neck", "cervical spine neck anatomy", "chin tuck exercise"],
    },
    {
        "chain": "neck",
        "title": "Looking Up to Rebound and Down to Hit Loads the Same Neck",
        "keyword": "basketball rebounding baseball batting neck pain",
        "sports": "basketball and baseball",
        "focus": "one athlete stares at the rim, the other at the ball, and both hold the neck still while the trunk moves underneath",
        "image_queries": ["basketball player looking up rebound", "neck muscle anatomy", "thoracic extension chair exercise"],
    },
    {
        "chain": "neck",
        "title": "Golfers Who Sit All Day Lose the Neck Rotation Their Swing Needs",
        "keyword": "golf desk posture neck rotation thoracic",
        "sports": "golf and desk work",
        "focus": "eight hours of screen time stiffens the upper back and neck, so the swing finds rotation somewhere it should not",
        "image_queries": ["office worker neck posture desk", "upper back neck anatomy", "prone y raise exercise"],
    },
]


def _build_topics():
    series_counter = {}
    topics = []
    for seed in TOPIC_SEEDS:
        chain = CHAINS[seed["chain"]]
        series = chain["series"]
        series_counter[series] = series_counter.get(series, 0) + 1
        episode = series_counter[series]
        topic = dict(seed)
        topic.setdefault("sport", "Cross-Sport")
        topic["series"] = series
        topic["episode"] = episode
        topic["topic_id"] = seed["chain"] + "-" + str(episode)
        for key in ("principle", "anatomy", "injury", "rehab", "terms"):
            topic.setdefault(key, chain[key])
        topics.append(topic)
    return topics


TOPICS = _build_topics()

USED_TOPICS_FILE = "used_topics.json"
SERIES_LINKS_FILE = "series_links.json"

# Series names stay English inside the code (keys in series_links.json), but a
# Korean blog shows them in Korean.
SERIES_KO = {
    "Rotation Science": "회전 과학",
    "Overhead Science": "머리 위 동작 과학",
    "Landing Science": "착지 과학",
    "Sprint Science": "전력 질주 과학",
    "Calf and Achilles": "종아리와 아킬레스",
    "Change of Direction": "방향 전환",
    "Hip Hinge": "힙 힌지",
    "Breathing and Bracing": "호흡과 브레이싱",
    "Elbow and Grip": "팔꿈치와 그립",
    "Ankle Mobility": "발목 가동성",
    "Single-Leg Balance": "한 발 균형",
    "Head and Neck": "머리와 목",
}


def series_display_name(series):
    series = (series or "").strip()
    return SERIES_KO.get(series, series)


def load_series_links():
    try:
        with open(SERIES_LINKS_FILE, "r") as f:
            return json.load(f)
    except Exception:
        return {}


def save_series_link(series, episode, title, url):
    links = load_series_links()
    if series not in links:
        links[series] = {}
    links[series][str(episode)] = {"title": title, "url": url}
    try:
        with open(SERIES_LINKS_FILE, "w") as f:
            json.dump(links, f, ensure_ascii=False)
        print("[Series Link] Saved: " + series + " episode " + str(episode))
    except Exception as e:
        print("[Series Link] Save failed: " + str(e))


def get_series_nav_html(topic):
    series = topic.get("series", "")
    episode = topic.get("episode", 1)
    if not series:
        return ""
    links = load_series_links()
    series_data = links.get(series, {})
    prev_html = ""
    next_html = ""
    prev_ep = str(episode - 1)
    if prev_ep in series_data:
        prev = series_data[prev_ep]
        prev_html = (
            '<a href="' + prev["url"] + '" style="display:flex;align-items:center;'
            'text-decoration:none;color:#1565c0;font-size:14px;font-weight:600;">'
            '◀ 이전 글: ' + prev["title"] + '</a>'
        )
    next_ep = str(episode + 1)
    if next_ep in series_data:
        nxt = series_data[next_ep]
        next_html = (
            '<a href="' + nxt["url"] + '" style="display:flex;align-items:center;'
            'text-decoration:none;color:#1565c0;font-size:14px;font-weight:600;">'
            '다음 글: ' + nxt["title"] + ' ▶</a>'
        )
    if not prev_html and not next_html:
        return ""
    html = (
        '<div style="background:#f0f4ff;border:2px solid #1565c0;border-radius:12px;'
        'padding:20px 24px;margin:40px 0;">'
        '<p style="font-weight:700;font-size:15px;color:#1565c0;margin-bottom:14px;">'
        '📚 ' + html_lib.escape(series_display_name(series)) + ' 시리즈의 다른 글</p>'
        '<div style="display:flex;flex-direction:column;gap:10px;">'
    )
    if prev_html:
        html += '<div>' + prev_html + '</div>'
    if next_html:
        html += '<div>' + next_html + '</div>'
    html += '</div></div>\n'
    return html


DEDUPE_THRESHOLD = 0.6
# The blog already has 500+ posts, so read every live title (150 per page).
MAX_POST_TITLE_LOOKUP = 2000
MAX_USED_TOPICS = 600

STOPWORDS = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with", "your", "you",
    "is", "are", "it", "that", "this", "when", "why", "how", "not", "no", "but", "at",
    "from", "by", "as", "be", "its", "they", "their", "same", "one", "two", "all", "more",
    "than", "both", "can", "into", "out", "up", "down", "get", "got", "have", "has", "was",
    "were", "will", "would", "could", "should", "there", "these", "those", "about", "over",
    # Korean function words (titles are Korean now)
    "그리고", "하지만", "그래서", "때문에", "위한", "대한", "이런", "그런", "저런",
    "있는", "없는", "하는", "것은", "것이", "수가", "수도", "정도", "경우", "때문",
}

HANGUL_RE = re.compile(r"[\uac00-\ud7a3]")


def normalize_text(value):
    value = (value or "").lower()
    value = re.sub(r"[^0-9a-z\uac00-\ud7a3\s]", " ", value)
    return re.sub(r"\s+", " ", value).strip()


def title_tokens(value):
    tokens = set()
    for token in normalize_text(value).split():
        if token in STOPWORDS:
            continue
        # Korean words are often two syllables ("무릎", "허리"), so keep them.
        if len(token) > 2 or (len(token) == 2 and HANGUL_RE.search(token)):
            tokens.add(token)
    return tokens


def title_similarity(a, b):
    ta, tb = title_tokens(a), title_tokens(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / float(len(ta | tb))


def is_duplicate_title(title, existing_titles, threshold=DEDUPE_THRESHOLD):
    """True if the title is the same topic as anything already published/queued."""
    norm = normalize_text(title)
    if not norm:
        return True
    for existing in existing_titles or []:
        other = normalize_text(existing)
        if not other:
            continue
        if norm == other:
            return True
        if len(norm) > 25 and len(other) > 25 and (norm in other or other in norm):
            return True
        if title_similarity(title, existing) >= threshold:
            return True
    return False


def load_used_topics():
    try:
        with open(USED_TOPICS_FILE, "r") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [str(item) for item in data if item]
    except Exception:
        pass
    return []


def save_used_topic(title):
    title = (title or "").strip()
    if not title:
        return
    used = load_used_topics()
    if title not in used:
        used.append(title)
    if len(used) > MAX_USED_TOPICS:
        used = used[-MAX_USED_TOPICS:]
    try:
        with open(USED_TOPICS_FILE, "w") as f:
            json.dump(used, f, ensure_ascii=False, indent=1)
    except Exception as e:
        print("[Dedup] Save failed: " + str(e))


def get_blogger_post_titles(max_titles=MAX_POST_TITLE_LOOKUP):
    """Look up titles of posts already live on Blogger (dedupe safety net).

    Falls back to an empty list on any failure so the run still dedupes
    against used_topics.json and never dies because of this lookup.
    """
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
        print("[Dedup] Google OAuth env missing - using used_topics.json only")
        return []
    try:
        access_token = get_access_token()
    except Exception as e:
        print("[Dedup] Blogger title lookup skipped: " + str(e))
        return []

    titles = []
    page_token = None
    pages = 0
    url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts"
    # Blogger returns at most 150 posts per page; 100 is safe on every API version.
    while len(titles) < max_titles and pages < 25:
        pages += 1
        params = {
            "maxResults": min(100, max_titles - len(titles)),
            "status": "live",
            "fields": "items(title),nextPageToken",
        }
        if page_token:
            params["pageToken"] = page_token
        try:
            response = requests.get(
                url,
                headers={"Authorization": "Bearer " + access_token},
                params=params,
                timeout=20,
            )
        except Exception as e:
            print("[Dedup] Blogger title lookup failed: " + str(e))
            break
        if response.status_code != 200:
            print("[Dedup] Blogger title lookup failed: HTTP " + str(response.status_code))
            break
        data = response.json()
        for item in data.get("items", []):
            post_title = (item.get("title") or "").strip()
            if post_title:
                titles.append(post_title)
        page_token = data.get("nextPageToken")
        if not page_token:
            break

    print("[Dedup] Loaded " + str(len(titles)) + " published titles from Blogger")
    return titles


TOPIC_ID_MARKER = "topic-id:"


def extract_topic_id(post_html):
    """Read the hidden topic id that every generated post carries."""
    match = re.search(r"<!--\s*" + TOPIC_ID_MARKER + r"\s*([A-Za-z0-9_.-]+)\s*-->", post_html or "")
    return match.group(1) if match else ""


def get_blogger_topic_ids(max_posts=200):
    """Topic ids of recently published posts (survives a lost used_topics.json)."""
    if not (GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET and GOOGLE_REFRESH_TOKEN):
        return set()
    try:
        access_token = get_access_token()
    except Exception as e:
        print("[Dedup] Topic id lookup skipped: " + str(e))
        return set()

    ids = set()
    page_token = None
    fetched = 0
    url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts"
    while fetched < max_posts:
        params = {
            "maxResults": min(100, max_posts - fetched),
            "status": "live",
            "fetchBodies": "true",
            "fields": "items(content),nextPageToken",
        }
        if page_token:
            params["pageToken"] = page_token
        try:
            response = requests.get(
                url,
                headers={"Authorization": "Bearer " + access_token},
                params=params,
                timeout=30,
            )
        except Exception as e:
            print("[Dedup] Topic id lookup failed: " + str(e))
            break
        if response.status_code != 200:
            print("[Dedup] Topic id lookup failed: HTTP " + str(response.status_code))
            break
        data = response.json()
        items = data.get("items", [])
        fetched += len(items)
        for item in items:
            topic_id = extract_topic_id(item.get("content", ""))
            if topic_id:
                ids.add(topic_id)
        page_token = data.get("nextPageToken")
        if not page_token or not items:
            break

    print("[Dedup] Found " + str(len(ids)) + " published topic ids in the last " + str(fetched) + " posts")
    return ids


def choose_topic(existing_titles=None, existing_topic_ids=None):
    """Pick a cross-sport topic that has never been published.

    Order: unused seed topic -> fresh LLM-generated topic -> error (never repeat).
    """
    blocked = [t for t in (list(existing_titles or []) + load_used_topics()) if t]
    used_ids = set(existing_topic_ids or [])
    candidates = [
        t for t in TOPICS
        if t.get("topic_id") not in used_ids and not is_duplicate_title(t["title"], blocked)
    ]
    random.shuffle(candidates)
    if candidates:
        print("[Dedup] " + str(len(candidates)) + " unused seed topics available")
        return candidates[0]

    print("[Dedup] All seed topics used - asking the LLM for a new topic")
    generated = generate_topic_with_llm(blocked)
    if generated:
        return generated
    raise Exception("No unused topic left and LLM topic generation failed")


# kept as an alias so older callers/tests keep working
def pick_topic(existing_titles=None, existing_topic_ids=None):
    return choose_topic(existing_titles, existing_topic_ids)


def get_access_token():
    print("[Auth] Requesting Google Access Token...")
    response = requests.post(
        "https://oauth2.googleapis.com/token",
        data={
            "client_id": GOOGLE_CLIENT_ID,
            "client_secret": GOOGLE_CLIENT_SECRET,
            "refresh_token": GOOGLE_REFRESH_TOKEN,
            "grant_type": "refresh_token"
        },
        timeout=10
    )
    if response.status_code != 200:
        raise Exception("Token request failed: " + response.text)
    print("[Auth] Done!")
    return response.json()["access_token"]


def generate_with_claude(prompt, max_tokens=4000, temperature=0.7):
    print("[AI] Calling Claude...")
    response = requests.post(
        "https://api.anthropic.com/v1/messages",
        headers={
            "x-api-key": ANTHROPIC_API_KEY,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json"
        },
        json={
            "model": "claude-sonnet-4-6",
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}]
        },
        timeout=300
    )
    if response.status_code != 200:
        raise Exception("Claude error: " + str(response.status_code) + " " + response.text[:200])
    return response.json()["content"][0]["text"]


def generate_with_gemini(prompt, max_tokens=4000, temperature=0.7):
    print("[AI] Calling Gemini...")
    response = requests.post(
        "https://generativelanguage.googleapis.com/v1beta/models/" + GEMINI_MODEL + ":generateContent",
        params={"key": GEMINI_API_KEY},
        json={
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        },
        timeout=300
    )
    if response.status_code != 200:
        raise Exception("Gemini error: " + str(response.status_code) + " " + response.text[:200])
    candidates = response.json().get("candidates", [])
    if not candidates:
        raise Exception("Gemini returned no candidates")
    parts = candidates[0].get("content", {}).get("parts", [])
    text_value = "".join(p.get("text", "") for p in parts)
    if not text_value.strip():
        raise Exception("Gemini returned empty text")
    return text_value


def generate_with_groq(prompt, max_tokens=4000, temperature=0.7):
    print("[AI] Calling Groq...")
    response = requests.post(
        "https://api.groq.com/openai/v1/chat/completions",
        headers={"Authorization": "Bearer " + GROQ_API_KEY, "Content-Type": "application/json"},
        json={
            "model": GROQ_MODEL,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": [{"role": "user", "content": prompt}],
        },
        timeout=180
    )
    if response.status_code != 200:
        raise Exception("Groq error: " + str(response.status_code) + " " + response.text[:200])
    return response.json()["choices"][0]["message"]["content"]


def generate_text(prompt, max_tokens=4000, temperature=0.7):
    """Generate text with the first provider that answers (Claude, Gemini, Groq)."""
    errors = []
    providers = []
    if ANTHROPIC_API_KEY:
        providers.append(("Claude", generate_with_claude))
    if GEMINI_API_KEY:
        providers.append(("Gemini", generate_with_gemini))
    if GROQ_API_KEY:
        providers.append(("Groq", generate_with_groq))
    if not providers:
        raise Exception("No LLM API key set (ANTHROPIC_API_KEY / GEMINI_API_KEY / GROQ_API_KEY)")
    for name, handler in providers:
        try:
            return handler(prompt, max_tokens=max_tokens, temperature=temperature)
        except Exception as e:
            errors.append(name + ": " + str(e))
            print("[AI] " + name + " failed: " + str(e)[:160])
    raise Exception("All LLM providers failed: " + " | ".join(errors)[:400])


def extract_json_object(raw):
    if not raw:
        return None
    match = re.search(r"\{.*\}", raw, re.DOTALL)
    if not match:
        return None
    try:
        return json.loads(match.group(0))
    except Exception:
        return None


def generate_topic_with_llm(existing_titles):
    """Ask the LLM for one brand-new cross-sport topic (used once seeds run out)."""
    recent = [t for t in existing_titles if t][:60]
    existing_block = "\n".join("- " + t for t in recent) if recent else "(없음)"
    prompt = (
        "당신은 스포츠 재활 블로그의 글감을 기획합니다.\n"
        "이 블로그는 한국어로 발행하므로 제목과 설명은 자연스러운 한국어로 쓰세요.\n\n"
        "두 가지 이상의 서로 다른 종목(야구, 골프, 테니스, 축구, 농구, 러닝, 수영, 배드민턴, "
        "배구, 사이클, 역도, 사무직)이 공유하는 움직임·자세 원리 하나를 골라, 근육 해부학, "
        "부상 기전, 짧은 재활 프로토콜로 이어지는 새 글감 하나를 만드세요.\n\n"
        "제목 스타일: 호기심을 끄는 한 문장, 45자 이내, 이모지 없음, 읽기 편한 한국어.\n"
        "keyword: 한국 독자가 검색할 법한 짧은 한국어 검색어(2~4단어).\n"
        "image_queries: 짧은 영어 스톡사진 검색어 정확히 3개(이미지 검색은 영어로 해야 잘 나옵니다), 이 순서로:\n"
        "  1) 실제 경기·자세 장면 (예: 'golfer back pain swing')\n"
        "  2) 해부학·움직임 클로즈업 (예: 'thoracic spine anatomy')\n"
        "  3) 재활·교정 운동 (예: 'open book thoracic rotation exercise')\n\n"
        "이미 발행한 주제는 재사용하거나 살짝 바꿔 쓰지 마세요:\n"
        + existing_block + "\n\n"
        "JSON 객체만 그대로 출력하세요. 마크다운 울타리 없이, 키는 이렇게:\n"
        '{"title": "한국어 제목", "keyword": "한국어 검색어", "sports": "종목 A와 종목 B", '
        '"series": "짧은 시리즈 이름", "principle": "공통 원리 한 문장", "anatomy": "근육과 관절", '
        '"injury": "부상·통증 양상", "rehab": "운동 2~3개", "focus": "공통 원인 한 문장", '
        '"image_queries": ["problem scene", "anatomy shot", "rehab exercise"]}'
    )
    try:
        raw = generate_text(prompt, max_tokens=1200, temperature=0.9)
    except Exception as e:
        print("[Topic] LLM generation failed: " + str(e))
        return None

    data = extract_json_object(raw)
    if not isinstance(data, dict):
        print("[Topic] LLM response was not valid JSON")
        return None

    title = str(data.get("title", "")).strip()
    keyword = str(data.get("keyword", "")).strip()
    focus = str(data.get("focus", "")).strip()
    anatomy = str(data.get("anatomy", "")).strip()
    injury = str(data.get("injury", "")).strip()
    rehab = str(data.get("rehab", "")).strip()
    queries = [q.strip() for q in data.get("image_queries", []) if isinstance(q, str) and q.strip()]
    if not title or is_duplicate_title(title, existing_titles):
        print("[Topic] LLM topic rejected (empty or duplicate)")
        return None
    if len(queries) < 2 or not (focus and anatomy and rehab):
        print("[Topic] LLM topic rejected (missing focus/anatomy/rehab/image queries)")
        return None

    topic = {
        "title": title,
        "keyword": keyword or title,
        "sport": "Cross-Sport",
        "series": str(data.get("series", "") or "교차 종목 과학").strip(),
        "episode": 1,
        "sports": str(data.get("sports", "") or "two sports").strip(),
        "focus": focus,
        "principle": str(data.get("principle", "") or focus).strip(),
        "anatomy": anatomy,
        "injury": injury,
        "rehab": rehab,
        "image_queries": queries[:3],
        "terms": sorted(title_tokens(keyword + " " + title + " " + " ".join(queries))),
        "topic_id": "llm-" + datetime.now().strftime("%Y%m%d"),
    }
    print("[Topic] LLM generated: " + title)
    return topic


BODY_MIN_CHARS = 1400
BODY_MAX_CHARS = 2400
BODY_HARD_LIMIT = 2600


def build_article_prompt(topic):
    """Prompt for one short, mobile-first cross-sport rehab article (Korean)."""
    series_info = ""
    if topic.get("episode", 1) > 1:
        series_info = (
            "이 글은 '" + series_display_name(topic.get("series", "")) + "' 시리즈의 "
            + str(topic["episode"]) + "번째 글입니다. 앞선 글보다 한 단계 더 깊이 들어가 주세요.\n\n"
        )

    return (
        "당신은 운동하는 일반인을 오래 가르쳐 온 스포츠 재활 코치이자 트레이너입니다.\n"
        "독자 한 사람에게 옆에서 말해 주듯, 경험 많고 다정한 코치의 말투로 씁니다.\n"
        "제목, 소제목, 본문, 표, 요약까지 전부 자연스러운 한국어로만 씁니다. "
        "근육·관절 이름처럼 꼭 필요한 전문 용어만 영어를 괄호로 병기해도 됩니다.\n"
        "번역투('~에 있어서', '~하는 것이 중요합니다', '이렇습니다')와 교과서 같은 설명문 말투는 쓰지 마세요. "
        "'~해 보세요', '~거든요', '~죠'처럼 독자에게 말을 거는 편한 구어체 존댓말을 쓰세요.\n\n"
        "## 글의 각도\n"
        "아래 초점 메모는 영문으로 적혀 있지만 참고용 정보일 뿐입니다. 내용을 자연스러운 한국어로 풀어 쓰세요.\n"
        + topic.get("sports", "두 종목") + "이 똑같이 쓰는 하나의 움직임·자세 원리를 보여 주고, "
        "그다음 해부학, 부상이 생기는 과정, 짧은 재활 루틴으로 이어 가세요.\n"
        "공통 움직임 원리: " + topic.get("principle", "") + "\n"
        "이 조합의 공통 원인: " + topic.get("focus", "") + "\n"
        "해부학 초점: " + topic.get("anatomy", "") + "\n"
        "부상 초점: " + topic.get("injury", "") + "\n"
        "재활 초점: " + topic.get("rehab", "") + "\n\n"
        + series_info
        + "## 첫 문단(지어낸 이야기 금지)\n"
        "독자가 지금 겪는 문제나 궁금증을 1~2문장으로 짚으며 시작하세요.\n"
        "가상의 고객, 이름, 클리닉 장면, 인용문은 절대 만들지 마세요. "
        "'제임스가 우리 클리닉에 들어왔는데' 같은 문장은 금지입니다.\n\n"
        "## 분량과 읽기 편함(반드시 지킬 것)\n"
        "- 본문 전체: 공백 포함 1400~2400자(모바일 2~3분 분량).\n"
        "- 문단은 2~3문장마다 줄바꿈하고, 4문장 이상 이어 붙이지 마세요.\n"
        "- 문장과 문장은 자연스럽게 이어지게 쓰세요. 'A는 B입니다. C는 D를 합니다.'처럼 "
        "끊어지는 나열이나 딱딱한 정의문을 반복하지 마세요.\n"
        "- 불릿은 정말 목록이 필요한 곳(두 종목이 요구하는 것 3가지, 경고 신호)에만 쓰고, "
        "나머지는 매끄러운 산문으로 풀어 주세요.\n"
        "- 도입부 채우기, 하려는 말 미리 요약하기, '오늘날 ~한 시대에' 같은 상투구는 금지입니다.\n\n"
        "## 구성(아래 소제목을 이 순서대로 사용)\n"
        "1. 짧은 도입 문단 2~3문장 - 독자가 느끼는 공통 문제.\n"
        "2. ## 같은 움직임, 두 가지 종목\n"
        "   두 종목이 몸에 똑같이 요구하는 것을 불릿 3개로.\n"
        "3. ## 그 부담을 받아내는 관절과 근육\n"
        "   짧게 설명한 뒤, 핵심 원리를 한 문장으로 [KEY]여기에 한 문장[/KEY]처럼 넣으세요.\n"
        "4. ## 부상은 이렇게 생깁니다\n"
        "   불릿 2~3개: 발생 기전, 첫 경고 신호, 위험이 큰 사람.\n"
        "5. ## 3단계 움직임 체크\n"
        "   정확히 세 줄, 각 줄은 '☐ '로 시작. 한 줄에 테스트 하나, 25자 이내.\n"
        "6. ## 재활 루틴\n"
        "   한 줄 소개 뒤에 [TABLE_START]와 [TABLE_END] 사이로 표를 넣으세요:\n"
        "   [TABLE_START]\n"
        "   운동|횟수·강도|목표 근육|왜 효과가 있나\n"
        "   (세 줄, 각 칸은 짧게)\n"
        "   [TABLE_END]\n"
        "7. [SUMMARY_START] 짧은 세 줄(각 90자 이내), 그리고 [SUMMARY_END]\n\n"
        "## 규칙\n"
        "- 소제목은 마크다운 '## '로 시작하는 한 줄입니다. 이모지 금지, 번호 소제목 금지, "
        "'[🦴 ...]' 같은 괄호 소제목 금지.\n"
        "- [KEY]...[/KEY], [TABLE_START]/[TABLE_END], [SUMMARY_START]/[SUMMARY_END]는 각각 정확히 한 번씩만 쓰세요.\n"
        "- 주요 검색어(" + topic.get("keyword", "") + ")에 해당하는 한국어 표현을 첫 60단어 안에 한 번, "
        "소제목 한 곳에 한 번 자연스럽게 넣으세요.\n"
        "- 전문 용어는 한 번, 일상적인 비유로 한 문장 안에 풀어 주세요.\n"
        "- 날카로운 통증, 저림, 점점 심해지는 붓기가 있으면 전문가에게 보라고 솔직하게 안내하세요.\n"
        "- 이미지에 대해 설명하거나 요청하지 마세요. 이미지는 따로 붙습니다.\n"
        "- 의학적 진단, 가짜 경력, 완치 약속은 금지입니다.\n\n"
        "카테고리: " + topic.get("sport", "Cross-Sport") + "\n"
        "주제: " + topic["title"] + "\n\n"
        "출력 형식(정확히 이대로):\n"
        "Title: (검색에 잘 걸리는 한국어 제목, 45자 이내, 핵심 검색어 포함)\n"
        "---\n"
        "(본문)"
    )


def parse_generated_post(full_text, topic):
    lines = (full_text or "").strip().split("\n")
    title = ""
    body_lines = []
    separator_found = False
    for line in lines:
        if not separator_found and (line.lower().startswith("title:") or line.startswith("제목:")):
            title = line.split(":", 1)[1].strip()
        elif line.strip() == "---":
            separator_found = True
        elif separator_found:
            body_lines.append(line)
    body = "\n".join(body_lines).strip()
    if not title:
        title = topic["title"]
    if not body:
        body = (full_text or "").strip()
    return title, body


def enforce_length(body, topic):
    """Ask for a tighter rewrite when the model overshoots the short format."""
    if len(body) <= BODY_HARD_LIMIT:
        return body
    print("[Length] Body is " + str(len(body)) + " chars - requesting a tighter rewrite")
    prompt = (
        "아래 글을 공백 포함 " + str(BODY_MIN_CHARS) + "~" + str(BODY_MAX_CHARS)
        + "자의 한국어 글로 다시 써 주세요.\n"
        "제목 없이 본문만, 짧은 문단(2~3문장), 불릿, 3단계 '☐' 체크리스트, "
        "세 줄짜리 [TABLE_START]...[TABLE_END] 표, [KEY]...[/KEY] 한 문장, "
        "[SUMMARY_START]...[SUMMARY_END] 세 줄은 그대로 유지하세요. "
        "이모지 금지, 지어낸 인물 금지, 새 섹션 금지. 말투는 친근한 코치의 구어체 한국어.\n"
        "다시 쓴 본문만 출력하세요.\n\n"
        "ARTICLE:\n" + body
    )
    try:
        shortened = generate_text(prompt, max_tokens=2000, temperature=0.4)
    except Exception as e:
        print("[Length] Rewrite failed, keeping original: " + str(e)[:160])
        return body
    shortened = (shortened or "").strip()
    if shortened.lower().startswith("title:"):
        shortened = shortened.split("---", 1)[-1].strip()
    if len(shortened) < 1100 or "[SUMMARY_START]" not in shortened:
        print("[Length] Rewrite rejected (too short or missing markers)")
        return body
    print("[Length] Rewritten to " + str(len(shortened)) + " chars")
    return shortened


def generate_post(existing_titles=None, existing_topic_ids=None):
    topic = choose_topic(existing_titles, existing_topic_ids)
    print("[Generate] Topic: " + topic["title"])

    prompt = build_article_prompt(topic)
    full_text = generate_text(prompt, max_tokens=3000, temperature=0.7)

    title, body = parse_generated_post(full_text, topic)
    body = enforce_length(body, topic)

    if len(title) > 110:
        title = title[:107].rstrip() + "..."

    print("[Done] Title: " + title)
    print("[Done] Length: " + str(len(body)) + " chars")
    return {"title": title, "body": body, "topic": topic}


IMAGE_POOL_SIZE = 8
IMAGE_NEUTRAL_TERMS = {
    "exercise", "training", "workout", "muscle", "pain", "stretch", "injury",
    "anatomy", "athlete", "sport", "rehab", "posture", "strength",
}


def _image_match_text(img):
    parts = [img.get("alt") or "", img.get("description") or ""]
    parts.extend(img.get("tags") or [])
    return " ".join(parts).lower()


def score_image_relevance(img, terms):
    """How well an image's alt/description/tags match the topic keywords."""
    text = _image_match_text(img)
    if not text.strip():
        return 0
    score = sum(1 for term in terms if term and term in text)
    if img.get("alt"):
        score += 1
    return score


def get_images_unsplash(keyword, count=IMAGE_POOL_SIZE):
    if not UNSPLASH_ACCESS_KEY:
        return []
    try:
        response = requests.get(
            "https://api.unsplash.com/search/photos",
            params={
                "query": keyword,
                "per_page": count,
                "orientation": "landscape",
                "client_id": UNSPLASH_ACCESS_KEY
            },
            timeout=15
        )
        if response.status_code == 200:
            images = []
            for photo in response.json().get("results", []):
                tags = []
                for tag in photo.get("tags", []) or []:
                    if isinstance(tag, dict) and tag.get("title"):
                        tags.append(tag["title"])
                images.append({
                    "url": photo["urls"]["regular"],
                    "alt": photo.get("alt_description") or photo.get("description") or keyword,
                    "description": photo.get("description") or "",
                    "tags": tags,
                    "author": photo["user"]["name"],
                    "author_url": photo["user"]["links"]["html"],
                    "source": "Unsplash"
                })
            return images
    except Exception as e:
        print("[Unsplash error] " + str(e))
    return []


def get_images_pexels(keyword, count=IMAGE_POOL_SIZE):
    if not PEXELS_API_KEY:
        return []
    try:
        response = requests.get(
            "https://api.pexels.com/v1/search",
            headers={"Authorization": PEXELS_API_KEY},
            params={"query": keyword, "per_page": count, "orientation": "landscape"},
            timeout=15
        )
        if response.status_code == 200:
            images = []
            for photo in response.json().get("photos", []):
                images.append({
                    "url": photo["src"]["large"],
                    "alt": photo.get("alt") or keyword,
                    "description": photo.get("alt") or "",
                    "tags": [],
                    "author": photo["photographer"],
                    "author_url": photo["photographer_url"],
                    "source": "Pexels"
                })
            return images
    except Exception as e:
        print("[Pexels error] " + str(e))
    return []


def get_images_pixabay(keyword, count=IMAGE_POOL_SIZE):
    if not PIXABAY_API_KEY:
        return []
    try:
        response = requests.get(
            "https://pixabay.com/api/",
            params={
                "key": PIXABAY_API_KEY,
                "q": keyword,
                "image_type": "photo",
                "orientation": "horizontal",
                "per_page": count,
                "safesearch": "true"
            },
            timeout=15
        )
        if response.status_code == 200:
            images = []
            for hit in response.json().get("hits", []):
                images.append({
                    "url": hit["webformatURL"],
                    "alt": keyword,
                    "description": hit.get("tags", ""),
                    "tags": [t.strip() for t in (hit.get("tags", "") or "").split(",") if t.strip()],
                    "author": hit["user"],
                    "author_url": "https://pixabay.com/users/" + hit["user"] + "-" + str(hit["user_id"]),
                    "source": "Pixabay"
                })
            return images
    except Exception as e:
        print("[Pixabay error] " + str(e))
    return []


def get_image_candidates(keyword, count=IMAGE_POOL_SIZE):
    """Return one candidate pool from the first image source that answers."""
    for name, fetcher in (
        ("Unsplash", get_images_unsplash),
        ("Pexels", get_images_pexels),
        ("Pixabay", get_images_pixabay),
    ):
        images = fetcher(keyword, count)
        if images:
            print("[Image] " + name + " returned " + str(len(images)) + " for '" + keyword + "'")
            return images
    print("[Image] All sources failed for '" + keyword + "'")
    return []


def pick_best_image(query, terms):
    """Pick the candidate whose alt/description actually matches the topic."""
    pool = get_image_candidates(query)
    if not pool:
        return None
    scored = sorted(pool, key=lambda img: score_image_relevance(img, terms), reverse=True)
    best_score = score_image_relevance(scored[0], terms)
    top = [img for img in scored if score_image_relevance(img, terms) == best_score][:3]
    chosen = dict(random.choice(top))
    chosen["query"] = query
    return chosen


def get_images_for_topic(topic, limit=2):
    """One image per role: intro (problem scene) and rehab (corrective exercise).

    image_queries order is [problem scene, anatomy/movement, rehab exercise],
    and each query gets its own single image. The intro query is searched first,
    then the rehab query; the anatomy query is only a fallback when a slot is
    empty, so we never waste an extra search or blur the two roles.
    """
    queries = [q for q in (topic.get("image_queries") or []) if q][:3]
    if not queries:
        queries = [topic.get("keyword") or topic.get("title", "")]
    terms = set(title_tokens(" ".join([
        topic.get("keyword", ""), topic.get("sports", ""), topic.get("focus", ""),
        " ".join(queries),
        " ".join(topic.get("terms", []) or []),
    ]))) | IMAGE_NEUTRAL_TERMS

    slots = [(0, "intro")]
    if len(queries) >= 3:
        slots.append((2, "rehab"))
        fallback_index = 1
    elif len(queries) == 2:
        slots.append((1, "rehab"))
        fallback_index = None
    else:
        fallback_index = None

    found = []
    seen_urls = set()
    for index, role in slots:
        if index >= len(queries):
            continue
        image = pick_best_image(queries[index], terms)
        if not image or image["url"] in seen_urls:
            continue
        seen_urls.add(image["url"])
        image["role"] = role
        found.append(image)

    if len(found) < limit and fallback_index is not None and fallback_index < len(queries):
        image = pick_best_image(queries[fallback_index], terms)
        if image and image["url"] not in seen_urls:
            seen_urls.add(image["url"])
            image["role"] = "fallback"
            found.append(image)
            print("[Image] fallback used for the missing slot")

    chosen = found[:limit]
    for index, image in enumerate(chosen):
        image["role"] = "intro" if index == 0 else "rehab"
        print("[Image] " + image["role"] + " = " + image.get("query", "") + " (" + image.get("source", "") + ")")
    return chosen


def get_images(keyword, count=3):
    """Kept for compatibility: first relevant images for one keyword."""
    terms = set(title_tokens(keyword)) | IMAGE_NEUTRAL_TERMS
    pool = get_image_candidates(keyword, max(count, IMAGE_POOL_SIZE))
    pool.sort(key=lambda img: score_image_relevance(img, terms), reverse=True)
    return pool[:count]


def render_inline(text):
    """Escape a text fragment, then apply the light inline formatting we allow."""
    text = html_lib.escape((text or "").strip(), quote=False)
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(
        r"##([^#\n]{2,60})##",
        r'<strong style="color:#1565c0;">\1</strong>',
        text,
    )
    text = re.sub(r"\[KEY\](.*?)\[/KEY\]", r"<strong>\1</strong>", text)
    return text


def clean_image_alt(img):
    alt = (img.get("alt") or img.get("query") or "Sports rehab exercise").strip()
    alt = re.sub(r"\s+", " ", alt).replace('"', "'")
    if len(alt) > 120:
        alt = alt[:117].rstrip() + "..."
    return alt


def make_table_html(table_text):
    rows = [r.strip() for r in table_text.strip().split("\n") if r.strip()]
    if not rows:
        return ""
    html = '<div style="overflow-x:auto;margin:24px 0;">'
    html += '<table style="width:100%;border-collapse:collapse;font-size:15px;">'
    for i, row in enumerate(rows):
        cols = row.split("|")
        html += "<tr>"
        for col in cols:
            cell = render_inline(col)
            if i == 0:
                html += '<th style="background:#1565c0;color:#fff;padding:10px 12px;text-align:left;border:1px solid #1565c0;">' + cell + "</th>"
            else:
                bg = "#fafbfe" if i % 2 == 0 else "#ffffff"
                html += '<td style="padding:9px 12px;text-align:left;border:1px solid #dde3f0;background:' + bg + ';">' + cell + "</td>"
        html += "</tr>"
    html += "</table></div>\n"
    return html


def make_summary_html(summary_text):
    lines = [l.strip() for l in summary_text.strip().split("\n") if l.strip()]
    html = '<div style="background:#eef5fd;border-left:5px solid #1565c0;border-radius:0 10px 10px 0;padding:18px 22px;margin:28px 0;">'
    html += '<p style="font-weight:700;font-size:16px;color:#1565c0;margin:0 0 10px 0;">핵심 정리</p>'
    for line in lines:
        html += '<p style="margin:6px 0;font-size:15px;line-height:1.7;color:#333;">&bull; ' + render_inline(line) + "</p>"
    html += "</div>\n"
    return html


def make_key_html(key_text):
    return (
        '<div style="background:#f4f7ff;border-left:5px solid #1565c0;border-radius:0 8px 8px 0;'
        'padding:16px 20px;margin:24px 0;">'
        '<p style="margin:0;font-size:16px;line-height:1.8;color:#1a1a2e;font-weight:600;">'
        + render_inline(key_text) + "</p></div>\n"
    )


def make_image_html(img, margin_top="0"):
    """Image block with a clean alt attribute and no visible credit line.

    Attribution stays in an HTML comment only, so the credit is recorded without
    a 'Photo by ...' line breaking up the article.
    """
    alt = clean_image_alt(img)
    html = '<div style="margin:28px 0;margin-top:' + margin_top + ';">'
    html += ('<img src="' + html_lib.escape(img["url"], quote=True) + '" alt="' + alt + '"'
             ' loading="lazy" style="width:100%;height:auto;border-radius:10px;display:block;"/>')
    credit = " ".join(x for x in [img.get("source", ""), img.get("author", ""), img.get("author_url", "")] if x)
    if credit:
        html += "<!-- image credit: " + credit.replace("--", "-") + " -->"
    html += "</div>\n"
    return html


def body_to_html(body, images, topic):
    sport_emoji = SPORT_EMOJI.get(topic.get("sport", ""), "🏆")

    series_badge = ""
    if topic.get("series"):
        series_badge = (
            '<div style="display:inline-block;background:#1565c0;color:#fff;'
            'font-size:13px;padding:5px 14px;border-radius:20px;margin-bottom:18px;font-weight:600;">'
            + sport_emoji + " " + html_lib.escape(series_display_name(topic["series"]))
            + " · " + str(topic.get("episode", 1)) + "편</div>\n"
        )

    intro_image = images[0] if images else None
    rehab_image = images[1] if len(images) > 1 else None
    rehab_image_used = False

    html = series_badge
    topic_id = topic.get("topic_id")
    if topic_id:
        # hidden marker: lets the next run recognise this topic even without used_topics.json
        html += "<!-- topic-id: " + str(topic_id) + " -->\n"
    if intro_image:
        html += make_image_html(intro_image)

    table_pattern = re.compile(r"\[TABLE_START\](.*?)\[TABLE_END\]", re.DOTALL)
    summary_pattern = re.compile(r"\[SUMMARY_START\](.*?)\[SUMMARY_END\]", re.DOTALL)
    key_pattern = re.compile(r"\[KEY\](.*?)\[/KEY\]", re.DOTALL)

    table_match = table_pattern.search(body)
    summary_match = summary_pattern.search(body)
    key_match = key_pattern.search(body)

    table_html = make_table_html(table_match.group(1)) if table_match else ""
    summary_html = make_summary_html(summary_match.group(1)) if summary_match else ""
    key_html = make_key_html(key_match.group(1)) if key_match else ""

    clean_body = table_pattern.sub("\n[TABLE_PLACEHOLDER]\n", body)
    clean_body = summary_pattern.sub("\n[SUMMARY_PLACEHOLDER]\n", clean_body)
    clean_body = key_pattern.sub("\n[KEY_PLACEHOLDER]\n", clean_body)

    headings = [h.strip() for h in re.findall(r"(?m)^#{2,3}\s+(.+)$", clean_body) if h.strip()]
    if len(headings) >= 8:
        toc = ('<div style="background:#f8f9ff;border:1px solid #dde3f0;border-radius:10px;'
               'padding:16px 22px;margin:22px 0;">'
               '<p style="font-weight:700;font-size:15px;color:#1565c0;margin:0 0 10px 0;">이 글의 순서</p><ol style="margin:0;padding-left:20px;">')
        for heading in headings:
            toc += '<li style="margin:5px 0;font-size:15px;color:#444;">' + render_inline(heading) + "</li>"
        toc += "</ol></div>\n"
        html += toc

    out = []
    bullets = []
    checks = []
    paragraph_count = 0

    def flush_lists():
        nonlocal bullets, checks
        if bullets:
            out.append(
                '<ul style="margin:0 0 18px 0;padding-left:22px;">'
                + "".join('<li style="margin:6px 0;font-size:16px;line-height:1.7;color:#333;">'
                          + render_inline(item) + "</li>" for item in bullets)
                + "</ul>\n"
            )
            bullets = []
        if checks:
            out.append(
                '<div style="background:#f7f9ff;border-radius:10px;padding:14px 18px;margin:0 0 20px 0;">'
                + "".join('<p style="margin:8px 0;font-size:16px;line-height:1.7;color:#1a1a2e;">'
                          '<span style="color:#1565c0;font-weight:700;margin-right:8px;">&#9744;</span>'
                          + render_inline(item) + "</p>" for item in checks)
                + "</div>\n"
            )
            checks = []

    for raw_line in clean_body.split("\n"):
        line = raw_line.strip()
        if not line:
            continue

        if line == "[TABLE_PLACEHOLDER]":
            flush_lists()
            if rehab_image and not rehab_image_used:
                out.append(make_image_html(rehab_image))
                rehab_image_used = True
            out.append(table_html)
            continue

        if line == "[SUMMARY_PLACEHOLDER]":
            flush_lists()
            if rehab_image and not rehab_image_used:
                out.append(make_image_html(rehab_image))
                rehab_image_used = True
            out.append(summary_html)
            continue

        if line == "[KEY_PLACEHOLDER]":
            flush_lists()
            out.append(key_html)
            continue

        heading_match = re.match(r"^(#{2,3})\s+(.+)$", line)
        if heading_match:
            flush_lists()
            tag = "h2" if len(heading_match.group(1)) == 2 else "h3"
            out.append(
                '<' + tag + ' style="margin:34px 0 12px 0;font-size:21px;font-weight:700;color:#1565c0;'
                'border-left:5px solid #1565c0;padding:2px 0 2px 12px;line-height:1.35;">'
                + render_inline(heading_match.group(2)) + "</" + tag + ">\n"
            )
            continue

        # legacy [emoji Heading] format from older drafts
        if line.startswith("[") and line.endswith("]") and len(line) > 3:
            flush_lists()
            heading = re.sub(r"^[^\w]+", "", line.strip("[]").strip())
            out.append(
                '<h2 style="margin:34px 0 12px 0;font-size:21px;font-weight:700;color:#1565c0;'
                'border-left:5px solid #1565c0;padding:2px 0 2px 12px;line-height:1.35;">'
                + render_inline(heading) + "</h2>\n"
            )
            continue

        check_match = re.match(r"^(?:\u2610|\[ ?\]) ?(.+)$", line)
        if check_match:
            if bullets:
                flush_lists()
            checks.append(check_match.group(1).strip())
            continue

        bullet_match = re.match(r"^[-*\u2022]\s+(.+)$", line)
        if bullet_match:
            if checks:
                flush_lists()
            bullets.append(bullet_match.group(1).strip())
            continue

        flush_lists()
        para_count = paragraph_count + 1
        paragraph_count = para_count
        rendered = render_inline(line)
        if paragraph_count == 1 and len(line) > 40:
            out.append('<p style="margin:0 0 18px 0;font-size:17px;line-height:1.85;color:#1a1a2e;font-weight:500;">'
                       + rendered + "</p>\n")
        else:
            out.append('<p style="margin:0 0 18px 0;font-size:16px;line-height:1.85;color:#333;">'
                       + rendered + "</p>\n")

    flush_lists()
    if rehab_image and not rehab_image_used:
        out.append(make_image_html(rehab_image))

    html += "".join(out)
    html += get_series_nav_html(topic)
    return html


def request_google_indexing(post_url):
    import json as json_lib, time, base64
    service_account_json = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON", "")
    if not service_account_json:
        print("[Indexing] GOOGLE_SERVICE_ACCOUNT_JSON not set - skipping")
        return
    try:
        sa_info = json_lib.loads(service_account_json)
        now = int(time.time())
        header = base64.urlsafe_b64encode(
            json_lib.dumps({"alg": "RS256", "typ": "JWT"}).encode()
        ).rstrip(b"=").decode()
        payload_data = {
            "iss": sa_info["client_email"],
            "scope": "https://www.googleapis.com/auth/indexing",
            "aud": "https://oauth2.googleapis.com/token",
            "exp": now + 3600,
            "iat": now
        }
        payload_b64 = base64.urlsafe_b64encode(
            json_lib.dumps(payload_data).encode()
        ).rstrip(b"=").decode()
        from cryptography.hazmat.primitives import hashes, serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        private_key = serialization.load_pem_private_key(
            sa_info["private_key"].encode(), password=None
        )
        sign_input = (header + "." + payload_b64).encode()
        signature = private_key.sign(sign_input, padding.PKCS1v15(), hashes.SHA256())
        jwt_token = header + "." + payload_b64 + "." + base64.urlsafe_b64encode(signature).rstrip(b"=").decode()
        token_response = requests.post(
            "https://oauth2.googleapis.com/token",
            data={"grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer", "assertion": jwt_token},
            timeout=10
        )
        if token_response.status_code != 200:
            print("[Indexing] Token request failed: " + token_response.text[:200])
            return
        access_token = token_response.json().get("access_token", "")
        index_response = requests.post(
            "https://indexing.googleapis.com/v3/urlNotifications:publish",
            headers={"Authorization": "Bearer " + access_token, "Content-Type": "application/json"},
            json={"url": post_url, "type": "URL_UPDATED"},
            timeout=10
        )
        if index_response.status_code == 200:
            print("[Indexing] Request sent successfully! ✅ " + post_url)
        else:
            print("[Indexing] Request failed: " + index_response.text[:200])
    except Exception as e:
        print("[Indexing error] " + str(e))


def send_telegram(title, post_url, topic):
    if not TELEGRAM_BOT_TOKEN or not TELEGRAM_CHAT_ID:
        return
    sport_emoji = SPORT_EMOJI.get(topic["sport"], "🏆")
    message = sport_emoji + " 새 글\n\n📌 " + title + "\n\n🔗 " + post_url
    try:
        response = requests.post(
            "https://api.telegram.org/bot" + TELEGRAM_BOT_TOKEN + "/sendMessage",
            json={"chat_id": TELEGRAM_CHAT_ID, "text": message},
            timeout=10
        )
        if response.status_code == 200:
            print("[Telegram] Sent!")
        else:
            print("[Telegram] Failed: " + response.text[:200])
    except Exception as e:
        print("[Telegram error] " + str(e))


def send_facebook(title, post_url, topic):
    if not FACEBOOK_PAGE_ID or not FACEBOOK_ACCESS_TOKEN:
        return
    sport_emoji = SPORT_EMOJI.get(topic["sport"], "🏆")
    message = sport_emoji + " " + title + "\n\n자세히 보기 👉 " + post_url
    try:
        response = requests.post(
            "https://graph.facebook.com/v19.0/" + FACEBOOK_PAGE_ID + "/feed",
            data={"message": message, "link": post_url, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=10
        )
        if response.status_code == 200:
            print("[Facebook] Shared!")
        else:
            print("[Facebook] Failed: " + response.text[:200])
    except Exception as e:
        print("[Facebook error] " + str(e))


def send_instagram(title, post_url, image_url, topic):
    instagram_account_id = os.environ.get("INSTAGRAM_ACCOUNT_ID", "")
    if not instagram_account_id or not FACEBOOK_ACCESS_TOKEN:
        return
    if not image_url:
        print("[Instagram] No image, skipping")
        return
    sport_emoji = SPORT_EMOJI.get(topic["sport"], "🏆")
    caption = sport_emoji + " " + title + "\n\n자세히 보기 👉 " + post_url
    try:
        r1 = requests.post(
            "https://graph.facebook.com/v19.0/" + instagram_account_id + "/media",
            data={"image_url": image_url, "caption": caption, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=30
        )
        if r1.status_code != 200:
            print("[Instagram] Container failed: " + r1.text[:200])
            return
        creation_id = r1.json().get("id", "")
        if not creation_id:
            print("[Instagram] No creation_id")
            return
        r2 = requests.post(
            "https://graph.facebook.com/v19.0/" + instagram_account_id + "/media_publish",
            data={"creation_id": creation_id, "access_token": FACEBOOK_ACCESS_TOKEN},
            timeout=30
        )
        if r2.status_code == 200:
            print("[Instagram] Shared!")
        else:
            print("[Instagram] Publish failed: " + r2.text[:200])
    except Exception as e:
        print("[Instagram error] " + str(e))


def post_to_blogger(post_data, images, retry=2):
    print("\n[Blogger] Starting post...")
    topic = post_data["topic"]
    # Cross-sport posts carry one broad label plus the two sports involved.
    labels = [sport_label(topic.get("sport", "")) or "교차 종목"]
    for sport_name in re.split(r",|\band\b|/|&|\+|×|·|와 |과 |및 ", topic.get("sports", "")):
        clean_sport = sport_name.strip()
        korean_label = sport_label(clean_sport)
        if korean_label and korean_label not in labels and len(korean_label) < 20:
            labels.append(korean_label)
    labels = labels[:5]

    for attempt in range(1, retry + 2):
        try:
            access_token = get_access_token()
            body_html = body_to_html(post_data["body"], images, topic)
            url = "https://www.googleapis.com/blogger/v3/blogs/" + BLOG_ID + "/posts?isDraft=false"
            headers = {
                "Authorization": "Bearer " + access_token,
                "Content-Type": "application/json"
            }
            payload = {
                "kind": "blogger#post",
                "title": post_data["title"],
                "content": body_html,
                "labels": labels,
                "status": "LIVE"
            }
            print("[Attempt " + str(attempt) + "] Title: " + post_data["title"])
            response = requests.post(url, headers=headers, json=payload, timeout=30)
            print("[Response] Status code: " + str(response.status_code))
            if response.status_code == 200:
                result = response.json()
                post_url = result.get("url", "")
                print("\nPublished!")
                print("   URL: " + post_url)
                save_series_link(topic.get("series", ""), topic.get("episode", 1), post_data["title"], post_url)
                request_google_indexing(post_url)
                send_telegram(post_data["title"], post_url, topic)
                send_facebook(post_data["title"], post_url, topic)
                image_url = images[0]["url"] if images else ""
                send_instagram(post_data["title"], post_url, image_url, topic)
                return True
            else:
                print("Failed: " + response.text[:300])
                if attempt <= retry:
                    print("[Retry] attempt " + str(attempt) + "...")
        except Exception as e:
            print("[Error] " + str(e))
            if attempt <= retry:
                print("[Retry] attempt " + str(attempt) + "...")
    return False


if __name__ == "__main__":
    print("=" * 50)
    print("AutoBlog Sports Publisher - Cross-Sport Rehab Edition (Korean)")
    print("Run time: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 50)
    try:
        # 1) look at what is already live so the same topic never ships twice
        existing_titles = get_blogger_post_titles()
        existing_topic_ids = get_blogger_topic_ids()
        post = generate_post(existing_titles, existing_topic_ids)
        # 2) two images only: the problem scene, then the rehab movement
        images = get_images_for_topic(post["topic"], limit=2)
        if post_to_blogger(post, images):
            # 3) remember both the published title and the seed idea
            save_used_topic(post["title"])
            save_used_topic(post["topic"].get("title", ""))
            print("\nAll done!")
        else:
            print("\nPublishing failed - topic left unused for the next run")
            exit(1)
    except Exception as e:
        print("\nError: " + str(e))
        import traceback
        traceback.print_exc()
        exit(1)
