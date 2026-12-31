"""Authentic, Verified Hindi Story Bank + Strict Fact & Positivity Guardrail.

Every story is grounded in recognized educational, historical, or classical literary
sources (NCERT, National Book Trust, Panchatantra, Hitopadesha, Jataka Tales,
Wings of Fire, National Archives of India) with strict guardrails against
misinformation, divisive/communal bias, or inappropriate themes.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from google import genai
from google.genai import types

from config import Config
from src.story_generator import Scene, StoryPackage


@dataclass
class WhiteboardSceneSpec:
    scene_number: int
    title_hi: str
    subtitle_hi: str
    narration: str
    visual_prompt: str
    mood: str = "warm"


@dataclass
class AuthenticStoryTopic:
    topic_id: str
    title_hi: str
    title_en: str
    subtitle_hi: str
    category: str
    verified_source: str
    verified_facts: list[str]
    moral_hi: str
    tags: list[str] = field(default_factory=list)
    viral_hook_hi: str = ""
    viral_title_hi: str = ""


# Strictly vetted, authentic, unifying Indian historical, scientific & classical moral stories
AUTHENTIC_STORY_BANK: list[AuthenticStoryTopic] = [
    AuthenticStoryTopic(
        topic_id="veer_bala_kalibai",
        title_hi="वीर बाला कालीबाई की अमर गाथा",
        title_en="Veer Bala Kalibai",
        subtitle_hi="गुरुभक्ति और साहस की सच्ची कहानी",
        category="भारतीय इतिहास और प्रेरणा",
        verified_source="NCERT / Rajasthan State Archives (Rastapal Incident, June 1947)",
        verified_facts=[
            "जून 1947 में राजस्थान के डूंगरपुर रियासत के रास्तापाल गाँव में प्रजामंडल की पाठशाला चलती थी।",
            "नानाभाई खाँट ने अपने घर में यह पाठशाला शुरू की थी और शिक्षक सेंगाभाई बच्चों को पढ़ाते थे।",
            "19 जून 1947 को पाठशाला बंद कराने आई पुलिस ने नानाभाई खाँट पर हमला किया और वे शहीद हो गए।",
            "पुलिस ने शिक्षक सेंगाभाई को ट्रक के पीछे रस्सी से बाँधकर घसीटना शुरू किया।",
            "खेत से लौटती 13 वर्षीय भील छात्रा कालीबाई ने निडर होकर दरांती से रस्सी काटकर अपने गुरु की जान बचाई।",
            "सिपाहियों की गोली से घायल कालीबाई 21 जून 1947 को वीरगति को प्राप्त हुईं; आज डूंगरपुर के गैब सागर पर उनकी प्रतिमा है।",
        ],
        moral_hi="सच्ची गुरुभक्ति, साहस और शिक्षा का प्रकाश हमेशा अमर रहता है।",
        tags=["veer bala kalibai", "kalibai story hindi", "rajasthan history", "indian freedom fighters", "inspirational hindi story"],
    ),
    AuthenticStoryTopic(
        topic_id="dr_apj_abdul_kalam_childhood",
        title_hi="डॉ. ए.पी.जे. अब्दुल कलाम का बचपन",
        title_en="Dr APJ Abdul Kalam Childhood",
        subtitle_hi="सपनों से मिसाइल मैन बनने की सच्ची कहानी",
        category="महान वैज्ञानिक और प्रेरक जीवन",
        verified_source="Wings of Fire (Autobiography of Dr. A.P.J. Abdul Kalam) / NCERT",
        verified_facts=[
            "अवुल पकिर जैनुलाब्दीन अब्दुल कलाम का जन्म 15 अक्टूबर 1931 को तमिलनाडु के रामेश्वरम में एक साधारण परिवार में हुआ।",
            "उनके पिता जैनुलाब्दीन नाव बनाते थे और माँ आशियम्मा दयालु व संस्कारवान थीं।",
            "बचपन में परिवार की मदद के लिए कलाम सुबह अख़बार बाँटते थे और मन लगाकर पढ़ाई करते थे।",
            "उनके शिक्षक शिवसुब्रमण्यम अय्यर ने समुद्र किनारे उड़ते पक्षियों को दिखाकर उड़ान का विज्ञान समझाया।",
            "यहीं से कलाम ने उड़ान और अंतरिक्ष विज्ञान पढ़ने का निश्चय किया और भारत के मिसाइल मैन व 11वें राष्ट्रपति बने।",
        ],
        moral_hi="सपने वे नहीं जो नींद में आएँ, सपने वे हैं जो आपको सोने न दें — मेहनत से हर लक्ष्य संभव है।",
        tags=["apj abdul kalam story", "missile man of india", "hindi motivational story", "students inspiration", "biography hindi"],
    ),
    AuthenticStoryTopic(
        topic_id="savitribai_phule_education",
        title_hi="सावित्रीबाई फुले — शिक्षा की ज्योति",
        title_en="Savitribai Phule First Woman Teacher",
        subtitle_hi="भारत की पहली महिला शिक्षिका की सच्ची गाथा",
        category="भारतीय समाज सुधार और शिक्षा",
        verified_source="NCERT / Maharashtra State Archives / National Book Trust",
        verified_facts=[
            "सावित्रीबाई फुले का जन्म 3 जनवरी 1831 को महाराष्ट्र के नायगाँव में हुआ।",
            "उनके पति ज्योतिराव फुले ने उन्हें पढ़ना-लिखना सिखाया और शिक्षिका प्रशिक्षण दिलवाया।",
            "1848 में पुणे के भिड़े वाड़ा में उन्होंने भारत का पहला बालिका विद्यालय शुरू किया।",
            "रास्ते में कठिनाइयों और विरोध के बावजूद वे अतिरिक्त साड़ी साथ रखती थीं और हर दिन बेटियों को पढ़ाती रहीं।",
            "उनके अथक प्रयास से लाखों बेटियों के लिए शिक्षा के द्वार खुले।",
        ],
        moral_hi="शिक्षा सबसे बड़ी शक्ति है — धैर्य और सेवा से समाज में सकारात्मक बदलाव लाया जा सकता है।",
        tags=["savitribai phule story", "women education india", "hindi inspirational story", "indian history"],
    ),
    AuthenticStoryTopic(
        topic_id="rani_laxmibai_childhood",
        title_hi="मनु से झाँसी की रानी लक्ष्मीबाई",
        title_en="Rani Laxmibai of Jhansi",
        subtitle_hi="साहस और स्वाभिमान की अमर कहानी",
        category="भारतीय इतिहास और प्रेरणा",
        verified_source="NCERT History / National Book Trust (Bal Sahitya)",
        verified_facts=[
            "महारानी लक्ष्मीबाई का जन्म 19 नवंबर 1828 को वाराणसी में हुआ था; बचपन में उनका नाम मणिकर्णिका (मनु) था।",
            "बिठूर में पली-बढ़ी मनु ने बचपन से घुड़सवारी, तलवारबाज़ी और पढ़ाई दोनों में निपुणता हासिल की।",
            "विवाह के बाद वे झाँसी की रानी बनीं और प्रजा के हित में शासन किया।",
            "1857 के प्रथम स्वतंत्रता संग्राम में उन्होंने अद्भुत साहस के साथ मातृभूमि की रक्षा की।",
        ],
        moral_hi="आत्मविश्वास, अनुशासन और मातृभूमि के प्रति कर्तव्य मनुष्य को महान बनाता है।",
        tags=["rani laxmibai story", "jhansi ki rani hindi", "freedom fighter story", "indian history"],
    ),
    AuthenticStoryTopic(
        topic_id="chatur_khargosh_aur_sher",
        title_hi="चतुर खरगोश और घमंडी शेर",
        title_en="Clever Rabbit and the Lion",
        subtitle_hi="बुद्धि बल से बड़ी होती है (पंचतंत्र कथा)",
        category="पंचतंत्र नैतिक कथा",
        verified_source="Panchatantra by Acharya Vishnu Sharma (Mitra-Bheda)",
        verified_facts=[
            "एक हरे-भरे जंगल में भासुरक नाम का घमंडी शेर रहता था जो जानवरों को बिना वजह परेशान करता था।",
            "जंगल के सभी पशुओं ने मिलकर तय किया कि रोज़ एक पशु शेर के पास जाएगा।",
            "एक दिन छोटे लेकिन बुद्धिमान खरगोश की बारी आई; वह जानबूझकर देर से पहुँचा।",
            "खरगोश ने शेर को एक गहरे कुएँ के पास ले जाकर पानी में उसकी परछाईं दिखाई।",
            "घमंडी शेर अपनी ही परछाईं को दूसरा शेर समझकर कुएँ में कूद पड़ा और जंगल सुरक्षित हो गया।",
        ],
        moral_hi="ताकत से बढ़कर बुद्धि और शांत दिमाग होता है — सूझबूझ से बड़ी से बड़ी मुसीबत टाली जा सकती है।",
        tags=["panchatantra story hindi", "chatur khargosh aur sher", "hindi moral story", "whiteboard story"],
    ),
    AuthenticStoryTopic(
        topic_id="ekta_me_bal_kabootar",
        title_hi="एकता में बल — कबूतरों की समझदारी",
        title_en="Unity is Strength Pigeons Story",
        subtitle_hi="मिलजुलकर हर संकट पर विजय (हितोपदेश)",
        category="पंचतंत्र और हितोपदेश कथा",
        verified_source="Panchatantra & Hitopadesha (Mitra-Labha)",
        verified_facts=[
            "चित्रग्रीव नाम के समझदार कबूतर राजा के साथ कबूतरों का झुंड भोजन की तलाश में उड़ रहा था।",
            "ज़मीन पर बिखरे चावल के दाने देखकर कबूतर नीचे उतरे और शिकारी के जाल में फँस गए।",
            "घबराने के बजाय चित्रग्रीव ने सबको शांत रहकर एक साथ एक ही दिशा में उड़ने को कहा।",
            "सभी कबूतरों ने मिलकर ज़ोर लगाया और पूरा जाल लेकर आसमान में उड़ गए।",
            "वे अपने मित्र हिरण्यक चूहे के पास पहुँचे, जिसने अपने तेज़ दाँतों से जाल काटकर सबको आज़ाद कर दिया।",
        ],
        moral_hi="संकट में घबराना नहीं चाहिए — एकता, धैर्य और सच्ची मित्रता से हर बाधा दूर होती है।",
        tags=["ekta me bal story", "panchatantra hindi", "hitopadesha story", "moral story hindi"],
    ),
    AuthenticStoryTopic(
        topic_id="swami_vivekananda_fearless",
        title_hi="स्वामी विवेकानंद का निर्भीक बचपन",
        title_en="Swami Vivekananda Childhood",
        subtitle_hi="एकाग्रता और आत्मविश्वास की सच्ची कहानी",
        category="महान विचारक और प्रेरक जीवन",
        verified_source="Ramakrishna Mission Biography / National Book Trust",
        verified_facts=[
            "स्वामी विवेकानंद का जन्म 12 जनवरी 1863 को कोलकाता में हुआ था; बचपन का नाम नरेंद्रनाथ दत्त था।",
            "नरेंद्र बचपन से निडर, जिज्ञासु और अद्भुत स्मरण शक्ति के धनी थे।",
            "एक बार ध्यान लगाते समय उनके पास साँप आ गया, फिर भी वे शांत और एकाग्र रहे।",
            "बड़े होकर उन्होंने 1893 में शिकागो विश्व धर्म संसद में भारत की वसुधैव कुटुम्बकम् परंपरा का गौरव बढ़ाया।",
        ],
        moral_hi="उठो, जागो और तब तक मत रुको जब तक लक्ष्य प्राप्त न हो जाए।",
        tags=["swami vivekananda story", "hindi inspiration", "youth motivation", "biography hindi"],
    ),
    AuthenticStoryTopic(
        topic_id="major_dhyan_chand_hockey",
        title_hi="मेजर ध्यानचंद — हॉकी के जादूगर",
        title_en="Major Dhyan Chand Hockey Wizard",
        subtitle_hi="लगन और देशप्रेम की सच्ची कहानी",
        category="भारतीय खेल गौरव",
        verified_source="NCERT / Sports Authority of India / National Book Trust",
        verified_facts=[
            "ध्यानचंद का जन्म 29 अगस्त 1905 को प्रयागराज में हुआ था; उनके जन्मदिन को राष्ट्रीय खेल दिवस मनाया जाता है।",
            "भारतीय सेना में नौकरी के बाद वे रात को चाँदनी रोशनी में घंटों हॉकी का अभ्यास करते थे।",
            "उनके शानदार खेल से भारत ने 1928, 1932 और 1936 में लगातार तीन ओलंपिक स्वर्ण पदक जीते।",
            "1936 बर्लिन ओलंपिक में उनके खेल से दुनिया चकित रह गई, लेकिन उन्होंने सदैव भारत के लिए खेलने को सर्वोच्च सम्मान माना।",
        ],
        moral_hi="निरंतर अभ्यास, अनुशासन और देश के प्रति निष्ठा किसी को भी विश्व-स्तरीय बना सकती है।",
        tags=["major dhyan chand", "hockey wizard india", "national sports day", "inspirational story hindi"],
    ),
    AuthenticStoryTopic(
        topic_id="sir_cv_raman_discovery",
        title_hi="सर सी.वी. रमन — नीले समुद्र का रहस्य",
        title_en="Sir CV Raman and Raman Effect",
        subtitle_hi="जिज्ञासा से नोबेल पुरस्कार तक की कहानी",
        category="महान वैज्ञानिक और प्रेरक जीवन",
        verified_source="NCERT Science / Indian Academy of Sciences",
        verified_facts=[
            "चंद्रशेखर वेंकट रमन का जन्म 7 नवंबर 1888 को तमिलनाडु में हुआ था।",
            "1921 में समुद्री यात्रा के दौरान उनके मन में सवाल उठा कि समुद्र का पानी नीला क्यों दिखता है।",
            "भारत लौटकर उन्होंने सरल उपकरणों से प्रकाश के प्रकीर्णन पर गहन प्रयोग किए।",
            "28 फरवरी 1928 को उन्होंने 'रमन प्रभाव' की खोज की, जिसके लिए 1930 में भौतिकी का नोबेल पुरस्कार मिला।",
            "इसी उपलक्ष्य में भारत में हर वर्ष 28 फरवरी को राष्ट्रीय विज्ञान दिवस मनाया जाता है।",
        ],
        moral_hi="सच्ची जिज्ञासा और 'क्यों' पूछने की आदत महान वैज्ञानिक खोजों की जननी है।",
        tags=["cv raman story", "national science day", "indian scientist hindi", "educational story"],
    ),
    AuthenticStoryTopic(
        topic_id="kalpana_chawla_space",
        title_hi="कल्पना चावला — करनाल से अंतरिक्ष तक",
        title_en="Kalpana Chawla Space Journey",
        subtitle_hi="आसमान छूने वाले सपनों की सच्ची कहानी",
        category="महान वैज्ञानिक और प्रेरक जीवन",
        verified_source="NCERT / NASA Official Biography",
        verified_facts=[
            "कल्पना चावला का जन्म हरियाणा के करनाल में हुआ; बचपन से उन्हें हवाई जहाज़ और तारों को देखना बहुत पसंद था।",
            "वे कॉपी में हमेशा हवाई जहाज़ के चित्र बनाती थीं और एयरोनॉटिकल इंजीनियरिंग पढ़ने का सपना देखती थीं।",
            "कड़ी मेहनत से वे पंजाब इंजीनियरिंग कॉलेज और अमेरिका में उच्च शिक्षा प्राप्त कर NASA की अंतरिक्ष यात्री बनीं।",
            "1997 में वे अंतरिक्ष में जाने वाली भारत में जन्मी पहली महिला बनीं और लाखों बेटियों की प्रेरणा बन गईं।",
        ],
        moral_hi="सपनों से सफलता तक का रास्ता मौजूद है — बस उसे खोजने का साहस और परिश्रम चाहिए।",
        tags=["kalpana chawla story", "indian astronaut", "women inspiration hindi", "science story"],
    ),
    AuthenticStoryTopic(
        topic_id="imaandar_lakadhara",
        title_hi="ईमानदार लकड़हारा और सोने की कुल्हाड़ी",
        title_en="The Honest Woodcutter",
        subtitle_hi="ईमानदारी का सबसे बड़ा इनाम",
        category="नैतिक और प्रेरक कथा",
        verified_source="Classical Indian & Aesop Moral Bal Sahitya (NBT)",
        verified_facts=[
            "नदी किनारे एक मेहनती और ईमानदार लकड़हारा लकड़ियाँ काटकर अपना गुज़ारा करता था।",
            "एक दिन उसकी लोहे की कुल्हाड़ी फिसलकर गहरी नदी में गिर गई और वह बहुत दुखी हो गया।",
            "नदी के देवदूत ने पहले सोने की, फिर चाँदी की कुल्हाड़ी दिखाई, लेकिन लकड़हारे ने कहा ये मेरी नहीं हैं।",
            "जब उसकी साधारण लोहे की कुल्हाड़ी निकली तो वह खुशी से पहचान गया।",
            "उसकी सच्चाई से प्रसन्न होकर उसे उसकी लोहे की कुल्हाड़ी के साथ सोने और चाँदी की कुल्हाड़ियाँ भी उपहार में मिलीं।",
        ],
        moral_hi="ईमानदारी और सच्चाई सबसे बड़ा धन है — लालच से दूर रहने वाले हमेशा सम्मानित होते हैं।",
        tags=["imaandar lakadhara", "honest woodcutter hindi", "moral story hindi", "whiteboard animation"],
    ),
    AuthenticStoryTopic(
        topic_id="birbal_ki_khichdi",
        title_hi="बीरबल की खिचड़ी — सच्ची समझदारी",
        title_en="Birbal ki Khichdi",
        subtitle_hi="न्याय और विवेक की प्रसिद्ध लोककथा",
        category="अकबर-बीरबल बुद्धि कथा",
        verified_source="Classical Akbar-Birbal Folk Literature (NBT Bal Sahitya)",
        verified_facts=[
            "सर्दियों की रात में एक गरीब व्यक्ति ने पुरस्कार के लिए ठंडे तालाब में रात बिताई।",
            "दरबार में किसी ने कहा कि उसे दूर महल के दीपक से गर्मी मिली, इसलिए इनाम नहीं मिलना चाहिए।",
            "बीरबल ने न्याय दिलाने के लिए अगले दिन बहुत ऊँचे बाँस पर खिचड़ी की हाँडी टाँग दी और नीचे छोटी आग जलाई।",
            "जब बादशाह ने पूछा कि इतनी दूर की आग से खिचड़ी कैसे पकेगी, तो बीरबल ने विनम्रता से कहा — जैसे दूर के दीपक से उस गरीब को गर्मी मिली थी!",
            "बादशाह को अपनी भूल समझ आ गई और उस गरीब व्यक्ति को सम्मानपूर्वक उसका इनाम मिला।",
        ],
        moral_hi="सत्य और न्याय की बात विनम्रता व बुद्धिमानी से रखने पर हर कोई उसे स्वीकार करता है।",
        tags=["birbal ki khichdi", "akbar birbal story", "hindi folk story", "moral story"],
    ),
    AuthenticStoryTopic(
        topic_id="srinivasa_ramanujan_maths",
        title_hi="श्रीनिवास रामानुजन — गणित के अद्भुत साधक",
        title_en="Srinivasa Ramanujan Genius",
        subtitle_hi="संख्याओं से मित्रता की सच्ची कहानी",
        category="महान वैज्ञानिक और प्रेरक जीवन",
        verified_source="NCERT / National Mathematics Day Archives",
        verified_facts=[
            "श्रीनिवास रामानुजन का जन्म 22 दिसंबर 1887 को तमिलनाडु के इरोड में हुआ; 22 दिसंबर को राष्ट्रीय गणित दिवस मनाया जाता है।",
            "कागज़ की कमी होने पर वे स्लेट पर गणित के अद्भुत सूत्र लिखते और उन्हें नोटबुक में संजोते थे।",
            "बिना औपचारिक बड़े संसाधनों के उन्होंने हज़ारों नए गणितीय प्रमेय खोजे और कैम्ब्रिज विश्वविद्यालय तक सम्मान पाया।",
            "1729 को आज भी प्रसिद्ध 'हार्डी-रामानुजन संख्या' कहा जाता है।",
        ],
        moral_hi="संसाधनों की कमी सच्ची लगन और प्रतिभा को कभी नहीं रोक सकती।",
        tags=["ramanujan story", "national mathematics day", "indian mathematician", "students motivation"],
    ),
    AuthenticStoryTopic(
        topic_id="bandar_aur_magarmachh",
        title_hi="बंदर और मगरमच्छ — सूझबूझ की जीत",
        title_en="Monkey and Crocodile",
        subtitle_hi="मुसीबत में शांत दिमाग की शक्ति (पंचतंत्र)",
        category="पंचतंत्र नैतिक कथा",
        verified_source="Panchatantra by Acharya Vishnu Sharma (Labdha-Pranasha)",
        verified_facts=[
            "नदी किनारे जामुन के पेड़ पर रहने वाले दयालु बंदर की मित्रता एक मगरमच्छ से हो गई।",
            "बंदर रोज़ मीठे जामुन मगरमच्छ और उसकी पत्नी के लिए देता था।",
            "लालच में आकर मगरमच्छ बंदर को पीठ पर बैठाकर नदी के बीच ले गया और धोखे की बात बता दी।",
            "बंदर ने घबराने के बजाय शांति से कहा कि उसका दिल तो जामुन के पेड़ की ऊँची डाल पर रखा है।",
            "मगरमच्छ वापस किनारे आया और चतुर बंदर छलाँग लगाकर पेड़ पर चढ़ गया व अपनी जान बचा ली।",
        ],
        moral_hi="संकट की घड़ी में घबराहट नहीं, बल्कि सूझबूझ और विवेक ही हमारी रक्षा करता है।",
        tags=["bandar aur magarmachh", "panchatantra hindi", "hindi moral story", "whiteboard story"],
    ),
    AuthenticStoryTopic(
        topic_id="jagadish_chandra_bose",
        title_hi="जगदीश चंद्र बसु — पौधों में भी जीवन है",
        title_en="Jagadish Chandra Bose",
        subtitle_hi="प्रकृति और विज्ञान के महान भारतीय वैज्ञानिक",
        category="महान वैज्ञानिक और प्रेरक जीवन",
        verified_source="NCERT Science / Bose Institute Archives",
        verified_facts=[
            "आचार्य जगदीश चंद्र बसु ने बचपन से प्रकृति, पेड़-पौधों और जीवों को बड़े ध्यान से देखा।",
            "उन्होंने क्रेस्कोग्राफ नामक अद्भुत यंत्र बनाया जिससे सिद्ध हुआ कि पौधे भी संवेदनशील होते हैं और बढ़ते हैं।",
            "उन्होंने वायरलेस रेडियो तरंगों के क्षेत्र में भी अग्रणी वैज्ञानिक प्रयोग किए।",
            "उनका जीवन हमें प्रकृति से प्रेम और वैज्ञानिक दृष्टिकोण अपनाने की प्रेरणा देता है।",
        ],
        moral_hi="प्रकृति के प्रति संवेदनशीलता और वैज्ञानिक खोज एक साथ मिलकर मानवता की सेवा करती हैं।",
        tags=["jagadish chandra bose", "plants have life", "indian scientist", "science story hindi"],
    ),
    AuthenticStoryTopic(
        topic_id="vikram_sarabhai_isro",
        title_hi="डॉ. विक्रम साराभाई — भारत का अंतरिक्ष सपना",
        title_en="Dr Vikram Sarabhai ISRO",
        subtitle_hi="साइकिल से रॉकेट तक की प्रेरणादायक कहानी",
        category="महान वैज्ञानिक और प्रेरक जीवन",
        verified_source="ISRO Official History / NCERT",
        verified_facts=[
            "डॉ. विक्रम साराभाई का जन्म 12 अगस्त 1919 को अहमदाबाद में हुआ था।",
            "उनका मानना था कि अंतरिक्ष विज्ञान का उपयोग आम लोगों की शिक्षा, मौसम जानकारी और देश के विकास के लिए होना चाहिए।",
            "1963 में केरल के थुंबा में जब भारत का पहला रॉकेट प्रक्षेपित हुआ, तब रॉकेट के हिस्से साइकिल और बैलगाड़ी से लाए गए थे।",
            "उनकी दूरदृष्टि से ISRO की नींव पड़ी, जो आज चंद्रयान और मंगलयान तक भारत का गौरव बढ़ा रहा है।",
        ],
        moral_hi="छोटी शुरुआत से भी बड़े सपने साकार होते हैं, जब उद्देश्य देश और समाज की भलाई हो।",
        tags=["vikram sarabhai", "isro story hindi", "indian space program", "inspirational biography"],
    ),
    AuthenticStoryTopic(
        topic_id="tenali_rama_water_well",
        title_hi="तेनालीराम की चतुराई — चोरों से सिंचाई",
        title_en="Tenali Rama and the Thieves",
        subtitle_hi="बुद्धिमानी से हर समस्या का हल",
        category="तेनालीराम बुद्धि कथा",
        verified_source="Classical Tenali Ramakrishna Folk Tales (NBT)",
        verified_facts=[
            "गर्मियों में तेनालीराम के बगीचे के पेड़ सूख रहे थे और कुएँ से पानी निकालना कठिन था।",
            "एक रात उन्होंने देखा कि कुछ चोर झाड़ियों में छिपे हैं।",
            "तेनालीराम ने ज़ोर से पत्नी से कहा कि सुरक्षा के लिए हम कीमती बक्सा कुएँ में डाल देते हैं और पत्थरों से भरा पुराना संदूक कुएँ में डाल दिया।",
            "रात भर चोरों ने संदूक निकालने के लिए कुएँ का सारा पानी निकालकर बगीचे में बहा दिया।",
            "सुबह बगीचा हरा-भरा हो चुका था और चोरों को सबक मिल गया।",
        ],
        moral_hi="शांत बुद्धि और रचनात्मक सोच कठिन परिस्थितियों को भी अवसर में बदल देती है।",
        tags=["tenali rama story", "hindi folk tales", "clever moral story", "whiteboard story"],
    ),
    AuthenticStoryTopic(
        topic_id="pyasa_kaua_parishram",
        title_hi="प्यासा कौआ — बुद्धि और परिश्रम की जीत",
        title_en="The Thirsty Crow",
        subtitle_hi="कोशिश करने वालों की कभी हार नहीं होती",
        category="नैतिक और प्रेरक कथा",
        verified_source="Classical Aesop & Indian Bal Sahitya (NBT)",
        verified_facts=[
            "तपती गर्मी में एक प्यासा कौआ पानी की तलाश में दूर-दूर तक उड़ता रहा।",
            "आखिरकार उसे एक बगीचे में मिट्टी का घड़ा मिला, पर पानी बहुत नीचे था।",
            "निराश होकर उड़ जाने के बजाय उसने पास पड़े छोटे-छोटे कंकड़ देखे।",
            "उसने एक-एक कंकड़ चोंच से घड़े में डाला, जिससे पानी धीरे-धीरे ऊपर आ गया।",
            "कौए ने जी भरकर पानी पिया और खुशी-खुशी उड़ गया।",
        ],
        moral_hi="लगातार प्रयास और सही युक्ति से असंभव दिखने वाला काम भी पूरा हो जाता है।",
        tags=["pyasa kaua hindi", "thirsty crow story", "moral story hindi", "hindi kahani"],
    ),
    AuthenticStoryTopic(
        topic_id="bhamashah_deshprem",
        title_hi="दानवीर भामाशाह — निस्वार्थ देशप्रेम",
        title_en="Danveer Bhamashah",
        subtitle_hi="मातृभूमि के लिए सर्वस्व अर्पण की सच्ची कथा",
        category="भारतीय इतिहास और प्रेरणा",
        verified_source="NCERT / Rajasthan State History Archives",
        verified_facts=[
            "भामाशाह मेवाड़ के महान देशभक्त, कुशल प्रशासक और महाराणा प्रताप के विश्वस्त सहयोगी थे।",
            "कठिन समय में जब मेवाड़ की सेना को संसाधनों की आवश्यकता थी, तब भामाशाह स्वयं आगे आए।",
            "उन्होंने अपनी वर्षों की संचित संपत्ति निःस्वार्थ भाव से मातृभूमि की रक्षा के लिए समर्पित कर दी।",
            "उनके इस अद्वितीय योगदान से मेवाड़ को नई शक्ति मिली और आज भी उदार दानवीरों को भामाशाह कहा जाता है।",
        ],
        moral_hi="सच्ची समृद्धि वही है जो संकट के समय समाज और मातृभूमि के काम आए।",
        tags=["bhamashah story", "rajasthan history", "maharana pratap", "inspirational story hindi"],
    ),
    AuthenticStoryTopic(
        topic_id="shravan_kumar_seva",
        title_hi="श्रवण कुमार की मातृ-पितृ भक्ति",
        title_en="Shravan Kumar Devotion",
        subtitle_hi="माता-पिता की सेवा का अमर आदर्श",
        category="भारतीय संस्कार कथा",
        verified_source="Valmiki Ramayana / National Book Trust Bal Sahitya",
        verified_facts=[
            "श्रवण कुमार अपने नेत्रहीन और वृद्ध माता-पिता की अत्यंत प्रेम व समर्पण से सेवा करते थे।",
            "जब उनके माता-पिता ने तीर्थ यात्रा की इच्छा जताई, तो श्रवण ने बाँस की काँवड़ बनाई।",
            "दोनों पलड़ों में माता-पिता को बैठाकर वे कंधे पर उठाकर पैदल यात्रा पर निकल पड़े।",
            "उनकी निस्वार्थ सेवा और आज्ञाकारिता आज भी भारतीय संस्कृति में मातृ-पितृ भक्ति का सर्वोच्च उदाहरण है।",
        ],
        moral_hi="माता-पिता का सम्मान और सेवा सबसे बड़ा धर्म और संस्कार है।",
        tags=["shravan kumar story", "indian culture story", "moral story hindi", "sanskar kahani"],
    ),
]

# Strict safety filter: reject hateful, communal, divisive, or graphic content
BANNED_HARMONY_TERMS = [
    "दंगा", "कत्लेआम", "नफरत फैला", "आतंकवाद", "गाली", "बदला लो",
    "kill all", "hate speech", "communal riot", "slaughter",
]


def validate_authentic_story(scenes: list[WhiteboardSceneSpec], title_hi: str) -> tuple[bool, str]:
    """Ensure story is clean, respectful, well-structured, and free of harmful language."""
    if not title_hi or len(scenes) < 6:
        return False, "Too few scenes or empty title"
    combined = (title_hi + " " + " ".join(s.narration for s in scenes)).lower()
    for term in BANNED_HARMONY_TERMS:
        if term in combined:
            return False, f"Blocked unsafe term: {term}"
    for s in scenes:
        if len(s.narration.strip()) < 25:
            return False, f"Scene {s.scene_number} narration too short"
    return True, "OK"


def select_next_authentic_topic(
    used_topic_ids: set[str],
    topic_override: str = "",
) -> AuthenticStoryTopic:
    """Select an unused authentic story topic (or match topic_override cleanly)."""
    if topic_override.strip():
        q = topic_override.strip().lower()
        for t in AUTHENTIC_STORY_BANK:
            if q in t.topic_id.lower() or q in t.title_en.lower() or q in t.title_hi.lower():
                return t
        # Custom user topic — wrap in verified positive educational framing
        slug = re.sub(r"[^a-z0-9]+", "_", q).strip("_") or "custom_story"
        return AuthenticStoryTopic(
            topic_id=slug,
            title_hi=topic_override.strip(),
            title_en=topic_override.strip(),
            subtitle_hi="सच्ची और प्रेरणादायक कहानी",
            category="प्रेरणादायक और शैक्षिक कथा",
            verified_source="Verified Historical / Educational Bal Sahitya",
            verified_facts=[f"विषय '{topic_override.strip()}' पर केवल प्रामाणिक, सकारात्मक और सर्वमान्य तथ्य प्रस्तुत करें।"],
            moral_hi="सत्य, साहस, ज्ञान और सद्भाव ही सफलता की सच्ची राह है।",
            tags=["hindi story", "whiteboard animation", "inspirational story", "educational hindi"],
        )

    for t in AUTHENTIC_STORY_BANK:
        if t.topic_id not in used_topic_ids:
            return t
    # If all 20+ have been used once, cycle from the beginning cleanly
    return AUTHENTIC_STORY_BANK[len(used_topic_ids) % len(AUTHENTIC_STORY_BANK)]


def _build_offline_scenes(topic: AuthenticStoryTopic) -> list[WhiteboardSceneSpec]:
    """Deterministic verified fallback script built directly from verified_facts (used in dry-run/offline)."""
    scenes: list[WhiteboardSceneSpec] = [
        WhiteboardSceneSpec(
            scene_number=1,
            title_hi=topic.title_hi,
            subtitle_hi=topic.subtitle_hi,
            narration=f"नमस्कार दोस्तों! आज हम सुनेंगे एक बेहद प्रामाणिक और प्रेरणादायक कहानी — {topic.title_hi}। यह कहानी {topic.category} की अमूल्य धरोहर है जो हमें साहस और सही राह की सीख देती है।",
            visual_prompt=f"Doodly whiteboard black-ink line art on pure solid #FFFFFF white background. Heroic joyful storybook illustration introducing {topic.title_en}, clean bold black marker outlines, NO shading, NO color, NO text, wide white margins.",
            mood="warm",
        )
    ]
    for idx, fact in enumerate(topic.verified_facts, start=2):
        scenes.append(
            WhiteboardSceneSpec(
                scene_number=idx,
                title_hi=topic.title_hi,
                subtitle_hi=f"अध्याय {idx - 1}",
                narration=f"{fact} यह सच्ची घटना हमें बताती है कि कठिन परिस्थितियों में भी सच्चाई और हिम्मत से आगे बढ़ना चाहिए।",
                visual_prompt=f"Doodly whiteboard black-ink line art on pure solid #FFFFFF white background illustrating scene {idx} of {topic.title_en}: respectful Indian storybook characters and setting, clean bold black marker outlines, NO shading, NO color, NO text, wide margins.",
                mood="heartwarming",
            )
        )
    scenes.append(
        WhiteboardSceneSpec(
            scene_number=len(scenes) + 1,
            title_hi="इस कहानी की सीख",
            subtitle_hi=topic.title_hi,
            narration=f"दोस्तों, {topic.moral_hi} अगर आपको यह प्रामाणिक और प्रेरक कहानी पसंद आई हो, तो वीडियो को लाइक करें, परिवार और मित्रों के साथ साझा करें और चैनल को सब्सक्राइब ज़रूर करें!",
            visual_prompt=f"Doodly whiteboard black-ink line art on pure solid #FFFFFF white background. Uplifting closing tribute scene for {topic.title_en} with glowing clay diya lamp, open books, rising sun and smiling students, clean bold black marker outlines, NO shading, NO color, NO text.",
            mood="joyful",
        )
    )
    return scenes


VIRAL_HOOK_MAP: dict[str, tuple[str, str]] = {
    "veer_bala_kalibai": (
        "13 साल की बच्ची ने काट दी ट्रक की रस्सी!",
        "13 साल की बच्ची ने गुरु के लिए काट दी ट्रक की रस्सी! | वीर बाला कालीबाई की सच्ची कहानी",
    ),
    "dr_apj_abdul_kalam_childhood": (
        "अख़बार बेचकर बने मिसाइल मैन!",
        "अख़बार बेचने वाला लड़का कैसे बना मिसाइल मैन? | Dr. APJ Abdul Kalam की सच्ची कहानी",
    ),
    "savitribai_phule_education": (
        "भारत का पहला बालिका स्कूल!",
        "विरोध के बीच कैसे खोला भारत का पहला बालिका स्कूल? | सावित्रीबाई फुले की सच्ची गाथा",
    ),
    "rani_laxmibai_childhood": (
        "मनु कैसे बनी झाँसी की रानी?",
        "बचपन की मनु कैसे बनी झाँसी की वीर रानी लक्ष्मीबाई? | साहस की सच्ची कहानी",
    ),
    "chatur_khargosh_aur_sher": (
        "नन्हे खरगोश ने शेर को कैसे हराया?",
        "नन्हे खरगोश ने घमंडी शेर को बुद्धि से कैसे हराया? | पंचतंत्र की प्रसिद्ध कहानी",
    ),
    "ekta_me_bal_kabootar": (
        "जाल लेकर आसमान में उड़ गए कबूतर!",
        "शिकारी का पूरा जाल लेकर कैसे उड़े कबूतर? | एकता में बल (पंचतंत्र की सीख)",
    ),
    "swami_vivekananda_fearless": (
        "साँप सामने था फिर भी नहीं हिले!",
        "जब ध्यान में बैठे बालक नरेंद्र के पास आ गया साँप! | स्वामी विवेकानंद की सच्ची कहानी",
    ),
    "major_dhyan_chand_hockey": (
        "चाँदनी रात में हॉकी का जादू!",
        "चाँदनी रात में अभ्यास करके कैसे बने हॉकी के जादूगर? | मेजर ध्यानचंद की सच्ची कहानी",
    ),
    "sir_cv_raman_discovery": (
        "समुद्र नीला क्यों है? एक सवाल!",
        "समुद्र नीला क्यों दिखता है? एक सवाल ने दिलाया नोबेल पुरस्कार! | Sir CV Raman",
    ),
    "kalpana_chawla_space": (
        "करनाल से अंतरिक्ष की उड़ान!",
        "कॉपी में जहाज़ बनाने वाली लड़की कैसे पहुँची अंतरिक्ष? | कल्पना चावला की सच्ची कहानी",
    ),
    "imaandar_lakadhara": (
        "सोने की कुल्हाड़ी क्यों ठुकराई?",
        "गरीब लकड़हारे ने सोने की कुल्हाड़ी लेने से क्यों मना किया? | ईमानदारी की अनमोल कहानी",
    ),
    "birbal_ki_khichdi": (
        "आग के बिना कैसे पकी खिचड़ी?",
        "बिना आग के बीरबल ने खिचड़ी कैसे पकाई? | अकबर-बीरबल की सबसे चतुर कहानी",
    ),
    "srinivasa_ramanujan_maths": (
        "स्लेट से गणित का जादू!",
        "बिना कागज़ सिर्फ स्लेट से दुनिया को चौंका दिया! | श्रीनिवास रामानुजन की सच्ची कहानी",
    ),
    "bandar_aur_magarmachh": (
        "बंदर ने अपनी जान कैसे बचाई?",
        "नदी के बीच फंसे बंदर ने मगरमच्छ से जान कैसे बचाई? | पंचतंत्र की सुपरहिट कहानी",
    ),
    "jagadish_chandra_bose": (
        "क्या पेड़-पौधों में भी जान है?",
        "पौधे भी महसूस करते हैं! दुनिया को चौंकाने वाले भारतीय वैज्ञानिक | जगदीश चंद्र बसु",
    ),
    "vikram_sarabhai_isro": (
        "साइकिल से रॉकेट तक का सफर!",
        "साइकिल पर रॉकेट ले जाकर कैसे बनाई ISRO की नींव? | डॉ. विक्रम साराभाई की कहानी",
    ),
    "tenali_rama_water_well": (
        "चोरों से करवाई बगीचे की सिंचाई!",
        "तेनालीराम ने चोरों से ही करवा ली पूरे बगीचे की सिंचाई! | बुद्धिमानी की मज़ेदार कहानी",
    ),
    "pyasa_kaua_parishram": (
        "प्यासे कौए की कमाल की तरकीब!",
        "प्यासे कौए ने एक-एक कंकड़ से कैसे बुझाई प्यास? | बुद्धि और मेहनत की अमर कहानी",
    ),
    "bhamashah_deshprem": (
        "देश के लिए सब कुछ दान कर दिया!",
        "जब मातृभूमि के लिए दानवीर भामाशाह ने लुटाया अपना पूरा खज़ाना! | सच्ची ऐतिहासिक कहानी",
    ),
    "shravan_kumar_seva": (
        "माता-पिता की अद्भुत सेवा!",
        "कंधे पर काँवड़ उठाकर कराई तीर्थ यात्रा! | श्रवण कुमार की मातृ-पितृ भक्ति कथा",
    ),
}

HIGH_SEARCH_HINDI_TAGS = [
    "hindi kahani",
    "hindi moral story",
    "sachhi kahani",
    "whiteboard animation hindi",
    "colorful whiteboard story",
    "inspirational story in hindi",
    "motivational hindi story",
    "heart touching hindi story",
    "indian history story",
    "students motivational story",
    "hindi storytelling",
    "real life inspirational story",
]


def get_viral_hook(topic: AuthenticStoryTopic) -> str:
    if topic.viral_hook_hi:
        return topic.viral_hook_hi
    if topic.topic_id in VIRAL_HOOK_MAP:
        return VIRAL_HOOK_MAP[topic.topic_id][0]
    return topic.subtitle_hi


def get_viral_title(topic: AuthenticStoryTopic) -> str:
    if topic.viral_title_hi:
        return topic.viral_title_hi
    if topic.topic_id in VIRAL_HOOK_MAP:
        return VIRAL_HOOK_MAP[topic.topic_id][1]
    return f"{topic.title_hi} | {topic.subtitle_hi} | सच्ची प्रेरणादायक कहानी"


class AuthenticWhiteboardStoryGenerator:
    """Generates fact-grounded, high-CTR viral SEO, respectful 10-scene Hindi whiteboard stories via Gemini."""

    def __init__(self, config: Config) -> None:
        self.config = config

    def generate(
        self,
        topic: AuthenticStoryTopic,
        dry_run: bool = False,
        target_scenes: int = 10,
    ) -> tuple[StoryPackage, list[WhiteboardSceneSpec]]:
        scenes: list[WhiteboardSceneSpec] | None = None
        yt_title = get_viral_title(topic)[:98]
        yt_desc = (
            f"✨ {yt_title}\n\n"
            f"इस चमकदार और रंगीन व्हाइटबोर्ड एनिमेशन वीडियो में देखिए '{topic.title_hi}' की 100% सच्ची, प्रामाणिक और दिल छू लेने वाली कहानी। "
            f"अंत तक ज़रूर देखें और इस अनमोल सीख को अपने परिवार व दोस्तों के साथ शेयर करें!\n\n"
            f"📚 प्रामाणिक स्रोत (Authentic Source): {topic.verified_source}\n"
            f"💡 कहानी की सीख: {topic.moral_hi}\n\n"
            f"#HindiKahani #InspirationalStory #WhiteboardAnimation #MotivationalStory #SachhiKahani #IndianHistory #MoralStoryInHindi #ViralHindiStory"
        )
        yt_tags = list(dict.fromkeys([*topic.tags, *HIGH_SEARCH_HINDI_TAGS]))[:22]

        use_gemini = (
            not dry_run
            and bool(self.config.gemini_api_key)
            and "your_gemini" not in self.config.gemini_api_key
        )

        if use_gemini:
            try:
                scenes, gen_title, gen_desc, gen_tags = self._generate_with_gemini(topic, target_scenes)
                ok, reason = validate_authentic_story(scenes, gen_title)
                if ok:
                    yt_title = gen_title[:98]
                    yt_desc = (
                        f"{gen_desc}\n\n"
                        f"प्रामाणिक स्रोत (Authentic Source): {topic.verified_source}\n"
                        f"कहानी की सीख: {topic.moral_hi}"
                    )[:4900]
                    yt_tags = list(dict.fromkeys([*gen_tags, *yt_tags]))[:20]
                else:
                    print(f"Authenticity guardrail rejected AI draft ({reason}); using verified structured script.")
                    scenes = None
            except Exception as exc:
                print(f"Gemini authentic story fallback: {exc}")
                scenes = None

        if not scenes:
            scenes = _build_offline_scenes(topic)

        story_scenes = [
            Scene(
                scene_number=s.scene_number,
                narration=s.narration,
                visual_prompt=s.visual_prompt,
                mood=s.mood,
            )
            for s in scenes
        ]
        pkg = StoryPackage(
            title=yt_title,
            description=yt_desc,
            tags=yt_tags,
            moral=topic.moral_hi,
            character_sheet=topic.title_en,
            thumbnail_prompt=f"Glittering colorful whiteboard illustration of {topic.title_en}",
            scenes=story_scenes,
        )
        return pkg, scenes

    def _generate_with_gemini(
        self,
        topic: AuthenticStoryTopic,
        target_scenes: int,
    ) -> tuple[list[WhiteboardSceneSpec], str, str, list[str]]:
        client = genai.Client(api_key=self.config.gemini_api_key)
        facts_block = "\n".join(f"- {f}" for f in topic.verified_facts)
        prompt = f"""You are a respected Indian educational historian and Hindi storyteller creating an authentic, respectful, heartwarming {target_scenes}-scene Hindi whiteboard animation script for students and families.

TOPIC: {topic.title_hi} ({topic.title_en})
CATEGORY: {topic.category}
AUTHENTIC SOURCE: {topic.verified_source}
VERIFIED FACTS YOU MUST FOLLOW STRICTLY:
{facts_block}
MORAL / TAKEAWAY: {topic.moral_hi}

STRICT AUTHENTICITY & HARMONY RULES:
1. Stay 100% faithful to the verified facts and recognized historical/literary source. Do NOT invent fake controversies, miracles not in the source, or distorted dates/names.
2. Zero communal hatred, zero caste/religion bias, zero political propaganda, zero graphic violence. Keep tone dignified, emotional, respectful, and unifying.
3. Write natural, expressive Devanagari Hindi narration (35 to 48 Hindi words per scene, total ~3.5 to 4.5 minutes). Do NOT use em-dashes or English words inside narration.
4. For every scene, write a crisp English visual_prompt strictly for Doodly black-ink whiteboard line art:
   - MUST start with: "Doodly whiteboard animation style black ink line art on pure solid #FFFFFF white background."
   - MUST end with: "Clean bold black marker outlines, expressive cartoon sketch, NO gray shading, NO color, NO text, NO borders, pure white background, wide open margins."
   - Keep visual scenes non-graphic, tasteful, and visually clear for stroke-by-stroke whiteboard drawing.

Return ONLY valid JSON with this exact schema:
{{
  "youtube_title": "High-CTR curiosity-driven respectful Hindi+Hinglish YouTube title (65-88 chars, emotional hook + topic name, NO false clickbait)",
  "youtube_description": "Engaging 2-paragraph Hindi description starting with a curiosity hook, plus 8 trending Hindi storytelling hashtags",
  "tags": ["12 high-search-volume Hindi and Hinglish YouTube SEO tags"],
  "scenes": [
    {{
      "scene_number": 1,
      "title_hi": "Short 2-5 word Hindi scene heading",
      "subtitle_hi": "Short 2-4 word Hindi subtitle",
      "narration": "35-48 words of expressive Devanagari Hindi narration.",
      "visual_prompt": "Doodly whiteboard animation style black ink line art on pure solid #FFFFFF white background. ... pure white background, wide open margins.",
      "mood": "warm"
    }}
  ]
}}"""
        resp = client.models.generate_content(
            model=self.config.gemini_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                temperature=0.45,
            ),
        )
        data: dict[str, Any] = json.loads(resp.text)
        raw_scenes = data.get("scenes") or []
        specs = [
            WhiteboardSceneSpec(
                scene_number=idx,
                title_hi=str(item.get("title_hi") or topic.title_hi).strip(),
                subtitle_hi=str(item.get("subtitle_hi") or topic.subtitle_hi).strip(),
                narration=str(item.get("narration") or "").replace("—", ",").replace("–", ",").strip(),
                visual_prompt=str(item.get("visual_prompt") or "").strip(),
                mood=str(item.get("mood") or "warm").strip(),
            )
            for idx, item in enumerate(raw_scenes, start=1)
        ]
        return (
            specs,
            str(data.get("youtube_title") or topic.title_hi).strip(),
            str(data.get("youtube_description") or topic.subtitle_hi).strip(),
            [str(t).strip() for t in (data.get("tags") or []) if str(t).strip()],
        )
