"""Complaint templates per intent and language.

Written to match the style of the B01 seeds (code-mixed, informal, typos, Indian operators),
but NOT copied from them: B01 is kept as a human-curated held-out test set.

Slots: {op} operator, {area} area, {city} city, {since} time phrase, {crowd} others-affected phrase,
{amt} amount, {plan} plan name, {days} number of days, {app} payment app, {gb} data amount.
"""

# --------------------------------------------------------------------------- shared slot values
SLOTS = {
    "English": {
        "since": ["since 7pm", "since morning", "for the last 2 hours", "since last night", "since evening", "from 6am", "since lunch"],
        "crowd": ["whole building has the same problem", "my neighbours are also facing it", "entire society is down",
                  "everyone in my family has no network", "people in my office also same issue", "full street has no internet"],
        "urgent": ["urgent, my father is in hospital", "this is an emergency", "need it urgently for work calls", "exam tomorrow, urgent"],
    },
    "Hinglish": {
        "since": ["subah se", "2 ghante se", "kal raat se", "7 baje se", "shaam se", "dopahar se", "kal se"],
        "crowd": ["pure building mein sabka same haal hai", "padosi bhi bol rahe unka bhi nahi chal raha", "society mein sabka band hai",
                  "ghar mein sabke phone pe same problem", "office mein bhi sabka gaya hua hai", "puri gali ka internet gaya"],
        "urgent": ["urgent hai, papa hospital mein hai", "emergency hai bhai", "office calls hai urgent", "kal exam hai jaldi karo"],
    },
    "Hindi": {
        "since": ["सुबह से", "2 घंटे से", "कल रात से", "शाम से", "दोपहर से", "कल से"],
        "crowd": ["पड़ोस में भी सबका यही हाल है", "पूरी बिल्डिंग में नेटवर्क नहीं है", "मोहल्ले में किसी का नहीं चल रहा",
                  "घर में सबके फोन में यही दिक्कत है", "पूरी गली का इंटरनेट बंद है"],
        "urgent": ["बहुत जरूरी है, पिताजी अस्पताल में हैं", "इमरजेंसी है", "ऑफिस का जरूरी काम है"],
    },
}

APPS = ["UPI", "PhonePe", "GPay", "Paytm", "net banking", "the app"]
PLANS = {"Jio": ["299", "349", "719", "2999", "61 booster"], "Airtel": ["299", "359", "719", "3359", "data booster 58"],
         "Vi": ["299", "479", "719", "Hero Unlimited 365"], "BSNL": ["STV 397", "STV 107", "199", "599"]}
VAS = ["caller tune", "Vi Movies", "gaming pack", "Wynk premium", "JioSaavn Pro", "astrology SMS pack", "cricket alerts"]

# --------------------------------------------------------------------------- templates
T = {
    # ===================== Network =====================
    "no_network": {
        "English": [
            "{op} network completely gone in {area} {since}, no signal at all and calls not going. {crowd}",
            "no service on my {op} sim {since}, cant call or use data. {crowd}",
            "{op} showing no signal in {area}, {city} {since}. is there some issue?",
            "my phone says emergency calls only {since}, {op} network is dead in {area}",
            "zero bars on {op} {since}. calls fail and internet is not working",
        ],
        "Hinglish": [
            "Bhai {op} ka network ekdum gayab hai {area} mein {since}, ek bhi tower nahi aa raha. {crowd}",
            "{op} ka signal {since} nahi aa raha, na call lag rahi na net chal raha. {crowd}",
            "No service dikha raha hai phone pe {since}, {city} mein {op} ka kuch issue hai kya??",
            "{area} mein {op} network bilkul band hai {since}, sirf emergency calls likha aa raha",
        ],
        "Hindi": [
            "{op} का नेटवर्क {since} बिलकुल नहीं है, न कॉल लग रही न नेट चल रहा। {crowd}",
            "{area} में {op} का सिग्नल {since} गायब है, फोन में नो सर्विस दिख रहा है",
            "{since} {op} सिम में नेटवर्क नहीं आ रहा, कॉल नहीं लग रही",
        ],
    },
    "fiber_down": {
        "English": [
            "{op} fiber down {since} in {area}, router showing red LOS light. {crowd}",
            "my {op} fibre line is dead {since}, wifi not working at all. need it for WFH",
            "internet down on {op} fiber connection in {area}, {city}. red light blinking on the router {since}",
            "fiber broadband not working {since}, router PON light off. {crowd}",
        ],
        "Hinglish": [
            "Mera {op} fiber {since} band hai, LOS wali red light blink kar rahi. {crowd}",
            "{op} fiber ka internet {since} nahi chal raha {area} mein, router pe red light hai",
            "wifi bilkul kaam nahi kar raha {since}, {op} fiber line dead hai. WFH hai yaar",
        ],
        "Hindi": [
            "{op} फाइबर {since} बंद है, राउटर पर लाल बत्ती जल रही है। {crowd}",
            "{area} में {op} फाइबर का इंटरनेट {since} नहीं चल रहा",
        ],
    },
    "broadband_down": {
        "English": [
            "our {op} broadband has no internet {since} and the landline is also dead. {crowd}",
            "{op} broadband not working in {area} {since}, DSL light is off on the modem",
            "broadband connection dropped suddenly {since}, modem lights off. {op} connection in {city}",
        ],
        "Hinglish": [
            "{op} broadband ka internet achanak chala gaya {since}, modem pe DSL light off hai. {crowd}",
            "Broadband {since} band hai {area} mein, {op} wala connection hai. {crowd}",
            "{op} ka broadband nahi chal raha {since}, landline bhi dead hai",
        ],
        "Hindi": [
            "{op} ब्रॉडबैंड {since} बंद है, {area} में {crowd}",
            "भाई साहब ब्रॉडबैंड चल ही नहीं रहा {since}, मोडम की लाइट बंद पड़ी है",
        ],
    },
    "call_drops_poor_coverage": {
        "English": [
            "calls keep dropping every few minutes on {op}, coverage in {area} is terrible lately",
            "{op} signal is very weak inside my house in {area}, calls disconnect again and again",
            "poor coverage near {area}, {city}. calls cut after 1 minute, thinking of switching from {op}",
        ],
        "Hinglish": [
            "{op} pe call baar baar cut ho rahi hai, ghar ke andar signal hi nahi rehta",
            "{area} mein {op} ka coverage bahut kharab hai, har call beech mein drop ho jati hai",
            "Call drop ki problem roz ho rahi hai {op} pe, network 1 bar pe atka rehta hai",
        ],
        "Hindi": [
            "मेरे इलाके में {op} का कवरेज बहुत खराब है, कॉल बार बार कटती है",
            "घर के अंदर {op} का सिग्नल नहीं आता, बात करते करते कॉल कट जाती है",
        ],
    },
    "5g_volte_drop": {
        "English": [
            "5G icon on {op} keeps appearing and disappearing, VoLTE calls cut in between",
            "{op} 5G not stable in {area}, phone switches to 4G and calls drop",
            "VoLTE not working on my {op} number, calls going on 2G and cutting",
        ],
        "Hinglish": [
            "5G ka symbol aata hai phir chala jata hai, {op} pe VoLTE calls beech me cut ho rahi hai",
            "{op} 5G {area} mein stable nahi hai, call ke time 4G pe aa jata hai aur cut",
        ],
        "Hindi": [
            "{op} का 5G आता जाता रहता है, VoLTE कॉल बीच में कट जाती है",
        ],
    },
    "slow_data": {
        "English": [
            "{op} data is extremely slow in the evening, cant even load whatsapp images",
            "internet speed on {op} is like 2G in {area} even though it shows 4G",
            "mobile data crawling on {op} {since}, speed test shows 0.3 mbps",
        ],
        "Hinglish": [
            "{op} ka data shaam ko bilkul crawl karta hai, video call tak nahi hoti",
            "Net bahut slow chal raha hai {op} pe {since}, 4G likha aata hai bas naam ka",
            "{area} mein {op} ki speed itni slow hai ki reel bhi load nahi hoti",
        ],
        "Hindi": [
            "{op} का इंटरनेट बहुत धीमा चल रहा है, वीडियो कॉल भी नहीं हो रही",
            "{since} {op} डेटा की स्पीड बहुत कम है, 4G दिखता है पर चलता नहीं",
        ],
    },
    # ===================== Billing =====================
    "duplicate_charge": {
        "English": [
            "I was charged twice for my {op} postpaid bill this month, both debits on the same date. please check",
            "double payment deducted for {op} bill via {app}, need the extra amount checked",
            "{op} took the bill amount of {amt} two times from my account",
        ],
        "Hinglish": [
            "{op} postpaid bill ka paisa do baar kat gaya {app} se, ek hi date pe dono debit",
            "Bill {amt} ka tha par 2 baar deduct hua, {op} please check karo",
        ],
        "Hindi": [
            "{op} पोस्टपेड बिल का पैसा दो बार कट गया है, कृपया जांच करें",
            "बिल {amt} का था लेकिन खाते से दो बार पैसे कटे हैं",
        ],
    },
    "unwanted_vas_charge": {
        "English": [
            "there is a {vas} charge on my {op} bill that I never subscribed to",
            "money getting deducted daily from my {op} balance for {vas}, I never activated it",
            "please stop {vas}, it got activated without my consent and {op} is charging me",
        ],
        "Hinglish": [
            "Bill me {vas} ka charge laga hai jo maine kabhi liya hi nahi, {op} ye kaise hua?",
            "Mere balance se roz paisa kat raha hai, koi {vas} activate ho gaya bina puche. band karo isko",
            "{op} ne bina puche {vas} chalu kar diya, har din paise cut ho rahe",
        ],
        "Hindi": [
            "मेरे बिल में {vas} का चार्ज लगा है जो मैंने कभी नहीं लिया",
            "बिना पूछे {vas} चालू कर दिया गया और रोज़ पैसे कट रहे हैं",
        ],
    },
    "bill_higher_than_plan": {
        "English": [
            "my {op} postpaid bill came {amt} this month while my plan is only 599, no breakup given",
            "bill amount is much higher than my plan, {op} charged {amt} without any explanation",
        ],
        "Hinglish": [
            "Is baar {op} ka bill {amt} aaya hai jabki plan 599 ka hai, koi detail nahi di",
            "Plan se kaafi zyada bill aaya hai {op} ka, {amt} kaise ho gaya?",
        ],
        "Hindi": [
            "पोस्टपेड बिल इस बार {amt} आया है जबकि प्लान 599 का है, कोई डिटेल नहीं दी गई",
            "{op} का बिल प्लान से बहुत ज्यादा आया है",
        ],
    },
    "dispute_charge": {
        "English": [
            "I want to dispute a charge on my {op} bill, I was billed for the full month when the connection was down half the time",
            "raising a dispute for wrong late fee added on my {op} bill",
            "charged for international calls I never made, want to dispute this {op} bill",
        ],
        "Hinglish": [
            "{op} bill pe galat late fee lagi hai, dispute raise karna hai",
            "Connection aadha mahina band tha phir bhi pura bill lagaya {op} ne, isko dispute karna hai",
        ],
        "Hindi": [
            "{op} बिल में गलत चार्ज लगा है, मुझे इस पर आपत्ति दर्ज करनी है",
        ],
    },
    # ===================== Recharge =====================
    "upi_recharge_not_reflected": {
        "English": [
            "did a recharge of {amt} through {app} on {op}, amount debited but plan not active yet",
            "{op} recharge failed but money got deducted via {app}, still showing old validity",
            "paid {amt} for {op} recharge using {app}, got the debit sms but no plan on my number",
        ],
        "Hinglish": [
            "{app} se {amt} ka recharge kiya, paisa kat gaya par plan active nahi hua abhi tak",
            "{op} recharge karaya {app} se, amount debit ho gaya lekin validity update nahi hui",
            "Paise kat gaye recharge ke par {op} pe koi pack nahi dikh raha",
        ],
        "Hindi": [
            "{app} से {amt} का रिचार्ज किया, पैसे कट गए लेकिन प्लान चालू नहीं हुआ",
            "रिचार्ज के पैसे कट गए पर {op} में वैलिडिटी नहीं बढ़ी",
        ],
    },
    "data_pack_mismatch": {
        "English": [
            "took the 1.5GB per day pack on {op} but getting only 1GB, validity also shows {days} days instead of 28",
            "{op} {plan} recharge done, validity added but data pack not showing in the app",
            "data booster on {op} not added after payment, balance shows 0GB",
        ],
        "Hinglish": [
            "{plan} recharge kiya tha {op} pe, validity add hui par data pack nahi dikh raha",
            "2GB roz wala pack liya tha par sirf 1GB mil raha hai {op} pe",
            "Booster pack ka data add nahi hua, {op} app me 0GB dikha raha",
        ],
        "Hindi": [
            "मैंने 1.5GB रोज़ वाला पैक लिया था लेकिन सिर्फ 1GB मिल रहा है",
            "{op} पर डेटा पैक का रिचार्ज किया पर डेटा नहीं जुड़ा",
        ],
    },
    # ===================== Activation =====================
    "mnp_port_in_stuck": {
        "English": [
            "ported my number to {op} {days} days back, port request still in process and new sim not active",
            "MNP to {op} rejected without any reason even though I entered the UPC code",
            "port in to {op} stuck, old operator released but {op} sim shows no service",
        ],
        "Hinglish": [
            "{op} me port-in kiya tha, UPC code bhi daala par request reject ho gaya koi reason nahi bataya",
            "Number port karaya {op} me {days} din pehle, abhi tak sim chalu nahi hui",
        ],
        "Hindi": [
            "{days} दिन पहले नंबर {op} में पोर्ट कराया था, अभी तक सिम चालू नहीं हुई",
        ],
    },
    "esim_activation_pending": {
        "English": [
            "scanned the {op} eSIM QR but it says activation pending for {days} days",
            "{op} eSIM not activating on my new phone, stuck on 'activating' screen",
        ],
        "Hinglish": [
            "eSIM ka QR scan kiya par 'activation pending' hi dikha raha hai {days} din se, {op} store wale bole the ho jayega",
            "{op} eSIM activate nahi ho raha naye phone me, kya karu",
        ],
        "Hindi": [
            "{op} ई-सिम का क्यूआर स्कैन किया पर {days} दिन से एक्टिवेशन पेंडिंग दिख रहा है",
        ],
    },
    "kyc_pending": {
        "English": [
            "bought a new {op} sim, they said KYC done but I keep getting KYC pending message and sim is not active",
            "{op} sim not activated even after aadhaar verification at the store {days} days ago",
        ],
        "Hinglish": [
            "Nayi {op} sim li thi, KYC ho gaya bole par sim chalu nahi hui, KYC pending ka message aata rehta hai",
            "Aadhaar se verify karaya tha {op} store pe par sim abhi bhi band hai",
        ],
        "Hindi": [
            "नई सिम ली थी, बोले केवाईसी हो गया पर अभी तक सिम चालू नहीं हुई",
            "{op} सिम का केवाईसी {days} दिन से पेंडिंग दिखा रहा है",
        ],
    },
    "fiber_activation_pending": {
        "English": [
            "{op} fiber installation done {days} days back but technician left without activating, router says not registered",
            "new {op} fiber connection installed but still no internet, activation pending",
        ],
        "Hinglish": [
            "{op} fiber lagwaya {days} din pehle, technician activate kiye bina chala gaya, router not registered dikha raha",
            "Naya {op} fiber connection laga hai par activation abhi tak nahi hua",
        ],
        "Hindi": [
            "{op} फाइबर लगवाया था पर अभी तक चालू नहीं हुआ, राउटर रजिस्टर नहीं हुआ",
        ],
    },
    # ===================== Other =====================
    "cancel_service": {
        "English": [
            "I want to cancel my {op} postpaid connection, got a better offer from another operator",
            "please close my {op} connection, the plan is too expensive for me",
            "how do I permanently disconnect my {op} fiber, moving to another city",
        ],
        "Hinglish": [
            "Mujhe {op} ka connection band karwana hai, dusre operator ka offer accha hai",
            "{op} postpaid cancel karna hai, plan bahut mehenga hai",
        ],
        "Hindi": [
            "मुझे अपना {op} कनेक्शन बंद करवाना है",
        ],
    },
    "spam_calls_dnd": {
        "English": [
            "getting 10-15 spam loan calls daily on my {op} number even after DND is on",
            "DND activated on {op} but promotional calls and sms keep coming",
        ],
        "Hinglish": [
            "Roz 10-15 spam calls aa rahe hai loan wale, DND on kiya hai fir bhi. Kya fayda DND ka",
            "{op} pe DND chalu hai phir bhi promotional call aate rehte hai",
        ],
        "Hindi": [
            "डीएनडी चालू है फिर भी रोज़ लोन वाले कॉल आ रहे हैं",
        ],
    },
    "intl_roaming_query": {
        "English": [
            "want to activate international roaming on {op} for my Dubai trip next week, which pack is best?",
            "is {op} roaming pack available for Singapore, travelling in {days} days",
        ],
        "Hinglish": [
            "International roaming pack activate karna hai next week Dubai trip ke liye, {op} ka kaunsa best rahega?",
            "{op} ka IR pack chahiye Thailand ke liye, kaise activate karu",
        ],
        "Hindi": [
            "विदेश यात्रा के लिए {op} का इंटरनेशनल रोमिंग पैक चालू करना है",
        ],
    },
}

# Ambiguous complaints: too little information to classify or act on. Category labels here are
# a best guess by the annotator (as in B01) and are expected to be unreliable.
AMBIGUOUS = {
    "English": ["need help pls call back", "something wrong with my account, plz check", "its not working again",
                "pls resolve my issue asap", "same problem as before, nobody fixed it", "not happy with the service, do something",
                "my phone has some issue", "why is this happening every time"],
    "Hinglish": ["Kuch bhi kaam nahi kar raha yaar, ab kya karu", "Phone me kuch dikkat hai, koi dekho",
                 "Fir se wahi problem ho rahi hai", "Mera issue abhi tak solve nahi hua", "Kya chal raha hai ye sab, theek karo"],
    "Hindi": ["मेरे फोन में कुछ गड़बड़ है, समझ नहीं आ रहा, कोई देख लो", "कुछ भी काम नहीं कर रहा है", "फिर से वही दिक्कत आ रही है"],
}

# Services and operators that make sense together.
SERVICE_FOR_INTENT = {
    "fiber_down": "Fiber", "fiber_activation_pending": "Fiber", "broadband_down": "Broadband",
}
OPERATORS_FOR_SERVICE = {"Mobile": ["Jio", "Airtel", "Vi", "BSNL"], "Fiber": ["Jio", "Airtel"], "Broadband": ["BSNL", "Airtel"]}
OP_DISPLAY = {("Jio", "Fiber"): "JioFiber", ("Airtel", "Fiber"): "Airtel Xstream"}

AREAS = {
    "Mumbai": ["Andheri West", "Powai", "Bandra East", "Malad"], "Bengaluru": ["HSR Layout", "Whitefield", "Koramangala", "Indiranagar"],
    "Delhi NCR": ["Dwarka", "Lajpat Nagar", "Rohini", "Noida Sector 62"], "Lucknow": ["Gomti Nagar", "Aliganj", "Hazratganj"],
    "Pune": ["Kothrud", "Baner", "Hinjewadi"], "Hyderabad": ["Gachibowli", "Kukatpally", "Madhapur"],
    "Chennai": ["Velachery", "T Nagar", "Adyar"], "Kolkata": ["Salt Lake", "Behala", "New Town"],
    "Jaipur": ["Malviya Nagar", "Vaishali Nagar"], "Ahmedabad": ["Satellite", "Navrangpura"],
    "Patna": ["Boring Road", "Kankarbagh"], "Indore": ["Vijay Nagar", "Palasia"],
}
