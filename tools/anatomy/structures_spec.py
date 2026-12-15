"""The muscles and tendons Zamor draws in Detailed, and which model elements make each one.

Each entry: id, display name, kind, body region (backend/knowledge_base/body_regions.yaml), and the
BodyParts3D element names (side removed, lower case) merged into it. `PROCEDURAL` structures are
absent from BodyParts3D 4.0 and are built by build_anatomy.py from landmarks.
"""

M, T, F, L = "muscle", "tendon", "fascia", "ligament"

STRUCTURES: list[tuple[str, str, str, str, list[str]]] = [
    # neck
    ("sternocleidomastoid", "Sternocleidomastoid", M, "neck", ["sternocleidomastoid"]),
    ("scalenes", "Scalenes", M, "neck", ["scalenus anterior", "scalenus medius", "scalenus posterior"]),
    ("splenius", "Splenius (capitis and cervicis)", M, "neck", ["splenius capitis", "splenius cervicis"]),
    ("semispinalis_neck", "Semispinalis (neck)", M, "neck", ["semispinalis capitis", "semispinalis cervicis"]),
    ("neck_erectors", "Neck erectors (longissimus and iliocostalis)", M, "neck", ["longissimus capitis", "longissimus cervicis", "iliocostalis cervicis"]),
    ("deep_neck_flexors", "Deep neck flexors", M, "neck", ["longus capitis", "rectus capitis anterior", "rectus capitis lateralis"]),
    ("suboccipitals", "Suboccipital muscles", M, "neck", ["rectus capitis posterior major", "rectus capitis posterior minor", "obliquus capitis inferior", "obliquus capitis superior"]),
    ("levator_scapulae", "Levator scapulae", M, "neck", ["levator scapulae"]),
    # shoulder
    ("deltoid_anterior", "Deltoid, front part", M, "shoulder", ["clavicular part of deltoid"]),
    ("deltoid_middle", "Deltoid, middle part", M, "shoulder", ["acromial part of deltoid"]),
    ("deltoid_posterior", "Deltoid, rear part", M, "shoulder", ["spinal part of deltoid"]),
    ("supraspinatus", "Supraspinatus", M, "shoulder", ["supraspinatus"]),
    ("infraspinatus", "Infraspinatus", M, "shoulder", ["infraspinatus muscle"]),
    ("teres_minor", "Teres minor", M, "shoulder", ["teres minor"]),
    ("subscapularis", "Subscapularis", M, "shoulder", ["subscapularis"]),
    ("teres_major", "Teres major", M, "shoulder", ["teres major"]),
    # upper arm
    ("biceps_long_head", "Biceps, long head", M, "upper_arm", ["long head of biceps brachii"]),
    ("biceps_short_head", "Biceps, short head", M, "upper_arm", ["short head of biceps brachii"]),
    ("brachialis", "Brachialis", M, "upper_arm", ["brachialis"]),
    ("coracobrachialis", "Coracobrachialis", M, "upper_arm", ["coracobrachialis"]),
    ("triceps_long_head", "Triceps, long head", M, "upper_arm", ["long head of triceps brachii"]),
    ("triceps_lateral_head", "Triceps, lateral head", M, "upper_arm", ["lateral head of triceps brachii"]),
    ("triceps_medial_head", "Triceps, medial head", M, "upper_arm", ["medial head of triceps brachii"]),
    # elbow
    ("brachioradialis", "Brachioradialis", M, "elbow", ["brachioradialis"]),
    ("pronator_teres", "Pronator teres", M, "elbow", ["humeral head of pronator teres", "ulnar head of pronator teres"]),
    ("supinator", "Supinator", M, "elbow", ["supinator"]),
    ("anconeus", "Anconeus", M, "elbow", ["anconeus"]),
    # forearm and wrist
    ("flexor_carpi_radialis", "Flexor carpi radialis", M, "forearm_wrist", ["flexor carpi radialis"]),
    ("flexor_carpi_ulnaris", "Flexor carpi ulnaris", M, "forearm_wrist", ["humeral head of flexor carpi ulnaris", "ulnar head of flexor carpi ulnaris"]),
    ("palmaris_longus", "Palmaris longus", M, "forearm_wrist", ["palmaris longus"]),
    ("flexor_digitorum_superficialis", "Flexor digitorum superficialis", M, "forearm_wrist", ["flexor digitorum superficialis"]),
    ("flexor_digitorum_profundus", "Flexor digitorum profundus", M, "forearm_wrist", ["flexor digitorum profundus"]),
    ("flexor_pollicis_longus", "Flexor pollicis longus", M, "forearm_wrist", ["flexor pollicis longus"]),
    ("pronator_quadratus", "Pronator quadratus", M, "forearm_wrist", ["pronator quadratus"]),
    ("extensor_carpi_radialis_longus", "Extensor carpi radialis longus", M, "forearm_wrist", ["extensor carpi radialis longus"]),
    ("extensor_carpi_radialis_brevis", "Extensor carpi radialis brevis", M, "forearm_wrist", ["extensor carpi radialis brevis"]),
    ("extensor_carpi_ulnaris", "Extensor carpi ulnaris", M, "forearm_wrist", ["extensor carpi ulnaris"]),
    ("extensor_digitorum", "Extensor digitorum", M, "forearm_wrist", ["extensor digitorum"]),
    ("extensor_digiti_minimi", "Extensor digiti minimi", M, "forearm_wrist", ["extensor digiti minimi"]),
    ("extensor_indicis", "Extensor indicis", M, "forearm_wrist", ["extensor indicis"]),
    ("abductor_pollicis_longus", "Abductor pollicis longus", M, "forearm_wrist", ["abductor pollicis longus"]),
    ("extensor_pollicis_brevis", "Extensor pollicis brevis", M, "forearm_wrist", ["extensor pollicis brevis"]),
    ("extensor_pollicis_longus", "Extensor pollicis longus", M, "forearm_wrist", ["extensor pollicis longus"]),
    # hand
    ("thenar_muscles", "Thumb muscles (thenar)", M, "hand", ["abductor pollicis brevis", "flexor pollicis brevis", "opponens pollicis"]),
    ("adductor_pollicis", "Adductor pollicis", M, "hand", ["oblique head of adductor pollicis", "transverse head of adductor pollicis"]),
    ("hypothenar_muscles", "Little-finger muscles (hypothenar)", M, "hand", ["abductor digiti minimi of hand", "flexor digiti minimi brevis of hand", "opponens digiti minimi of hand"]),
    ("hand_interossei", "Interossei of the hand", M, "hand", ["set of dorsal interossei of hand", "set of palmar interossei of hand"]),
    # upper back
    ("trapezius_upper", "Trapezius, upper part", M, "upper_back", ["descending part of trapezius"]),
    ("trapezius_middle", "Trapezius, middle part", M, "upper_back", ["transverse part of trapezius"]),
    ("trapezius_lower", "Trapezius, lower part", M, "upper_back", ["ascending part of trapezius"]),
    ("rhomboid_major", "Rhomboid major", M, "upper_back", ["rhomboid major"]),
    ("rhomboid_minor", "Rhomboid minor", M, "upper_back", ["rhomboid minor"]),
    ("latissimus_dorsi", "Latissimus dorsi", M, "upper_back", []),
    ("thoracic_erectors", "Mid-back erectors", M, "upper_back", ["iliocostalis thoracis", "spinalis thoracis", "semispinalis thoracis"]),
    # chest
    ("pectoralis_major_clavicular", "Pectoralis major, upper part", M, "chest", ["clavicular part of pectoralis major"]),
    ("pectoralis_major_sternocostal", "Pectoralis major, middle part", M, "chest", ["sternocostal part of pectoralis major"]),
    ("pectoralis_major_abdominal", "Pectoralis major, lower part", M, "chest", ["abdominal part of pectoralis major"]),
    ("pectoralis_minor", "Pectoralis minor", M, "chest", ["pectoralis minor"]),
    ("serratus_anterior", "Serratus anterior", M, "chest", ["serratus anterior"]),
    ("subclavius", "Subclavius", M, "chest", ["subclavius"]),
    # trunk
    ("rectus_abdominis", "Rectus abdominis", M, "trunk_obliques", []),
    ("external_oblique", "External oblique", M, "trunk_obliques", ["external oblique"]),
    # lower back
    ("iliocostalis_lumborum", "Iliocostalis lumborum", M, "lumbar", ["iliocostalis lumborum"]),
    ("longissimus_thoracis", "Longissimus thoracis", M, "lumbar", ["longissimus thoracis"]),
    ("lumbar_rotators", "Deep lumbar rotators", M, "lumbar", ["lumbar rotator"]),
    # glutes and hip abductors
    ("gluteus_maximus", "Gluteus maximus", M, "hip_glutes", ["gluteus maximus"]),
    ("gluteus_medius", "Gluteus medius", M, "hip_glutes", ["gluteus medius"]),
    ("gluteus_minimus", "Gluteus minimus", M, "hip_glutes", ["gluteus minimus"]),
    ("tensor_fasciae_latae", "Tensor fasciae latae", M, "hip_glutes", ["tensor fasciae latae"]),
    ("piriformis", "Piriformis", M, "hip_glutes", ["piriformis"]),
    ("deep_hip_rotators", "Deep hip rotators", M, "hip_glutes", ["gemellus inferior", "gemellus superior", "obturator internus", "obturator externus", "quadratus femoris"]),
    # adductors
    ("adductor_longus", "Adductor longus", M, "hip_adductors", ["adductor longus"]),
    ("adductor_brevis", "Adductor brevis", M, "hip_adductors", ["adductor brevis"]),
    ("adductor_magnus", "Adductor magnus", M, "hip_adductors", ["adductor magnus", "adductor minimus"]),
    ("gracilis", "Gracilis", M, "hip_adductors", ["gracilis"]),
    ("pectineus", "Pectineus", M, "hip_adductors", ["pectineus"]),
    # hip flexors
    ("psoas_major", "Psoas major", M, "hip_flexors", ["psoas major"]),
    ("iliacus", "Iliacus", M, "hip_flexors", ["iliacus"]),
    ("sartorius", "Sartorius", M, "hip_flexors", ["sartorius"]),
    # quadriceps
    ("rectus_femoris", "Rectus femoris", M, "quadriceps", ["rectus femoris"]),
    ("vastus_lateralis", "Vastus lateralis", M, "quadriceps", ["vastus lateralis"]),
    ("vastus_medialis", "Vastus medialis", M, "quadriceps", ["vastus medialis"]),
    ("vastus_intermedius", "Vastus intermedius", M, "quadriceps", ["vastus intermedius"]),
    # hamstrings
    ("biceps_femoris_long_head", "Biceps femoris, long head", M, "hamstrings", ["long head of biceps femoris"]),
    ("biceps_femoris_short_head", "Biceps femoris, short head", M, "hamstrings", ["short head of biceps femoris"]),
    ("semitendinosus", "Semitendinosus", M, "hamstrings", ["semitendinosus"]),
    ("semimembranosus", "Semimembranosus", M, "hamstrings", ["semimembranosus"]),
    # knee
    ("patellar_tendon", "Patellar tendon", T, "knee", []),
    ("quadriceps_tendon", "Quadriceps tendon", T, "knee", []),
    ("iliotibial_band", "Iliotibial band", F, "knee", ["iliotibial tract"]),
    ("popliteus", "Popliteus", M, "knee", ["popliteus"]),
    # calves
    ("gastrocnemius_medial", "Gastrocnemius, inner head", M, "calves", ["medial head of gastrocnemius"]),
    ("gastrocnemius_lateral", "Gastrocnemius, outer head", M, "calves", ["lateral head of gastrocnemius"]),
    ("soleus", "Soleus", M, "calves", ["soleus"]),
    ("plantaris", "Plantaris", M, "calves", ["plantaris"]),
    # shin
    ("tibialis_anterior", "Tibialis anterior", M, "shin", ["tibialis anterior"]),
    ("extensor_digitorum_longus", "Extensor digitorum longus", M, "shin", ["extensor digitorum longus"]),
    ("extensor_hallucis_longus", "Extensor hallucis longus", M, "shin", ["extensor hallucis longus"]),
    ("fibularis_tertius", "Fibularis tertius", M, "shin", ["fibularis tertius"]),
    # achilles
    ("achilles_tendon", "Achilles tendon", T, "achilles", ["calcaneal tendon"]),
    # ankle
    ("fibularis_longus", "Fibularis longus (peroneal)", M, "ankle_foot", ["fibularis longus"]),
    ("fibularis_brevis", "Fibularis brevis (peroneal)", M, "ankle_foot", ["fibularis brevis"]),
    ("tibialis_posterior", "Tibialis posterior", M, "ankle_foot", ["tibialis posterior"]),
    ("flexor_digitorum_longus", "Flexor digitorum longus", M, "ankle_foot", ["flexor digitorum longus"]),
    ("flexor_hallucis_longus", "Flexor hallucis longus", M, "ankle_foot", ["flexor hallucis longus"]),
    # foot
    ("plantar_fascia", "Plantar fascia", F, "foot", []),
    ("abductor_hallucis", "Abductor hallucis", M, "foot", ["abductor hallucis"]),
    ("flexor_digitorum_brevis", "Flexor digitorum brevis", M, "foot", ["flexor digitorum brevis"]),
    ("abductor_digiti_minimi_foot", "Abductor digiti minimi (foot)", M, "foot", ["abductor digiti minimi of foot"]),
    ("quadratus_plantae", "Quadratus plantae", M, "foot", ["flexor accessorius"]),
    ("adductor_hallucis", "Adductor hallucis", M, "foot", ["oblique head of adductor hallucis", "transverse head of adductor hallucis"]),
    ("extensor_hallucis_brevis", "Extensor hallucis brevis", M, "foot", ["extensor hallucis brevis"]),
    ("foot_deep_muscles", "Deep foot muscles (lumbricals and interossei)", M, "foot", [
        "first lumbrical of foot", "second lumbrical of foot", "third lumbrical of foot", "fourth lumbrical of foot",
        "first plantar interosseous of foot", "second plantar interosseous of foot", "third plantar interosseous of foot",
        "flexor digiti minimi brevis of foot", "opponens digiti minimi of foot"]),
    ("long_plantar_ligament", "Long plantar ligament", L, "foot", ["long plantar ligament"]),
]

PROCEDURAL = {"latissimus_dorsi", "rectus_abdominis", "patellar_tendon", "quadriceps_tendon", "plantar_fascia"}

# Skeleton shown for context (never coloured, never selectable): element names matching this.
BONE_PATTERN = (
    r"vertebra|\brib\b|femur|tibia|fibula|humerus|radius|ulna|scapula|clavicle|sternum|manubrium|xiphoid|hip bone|sacrum|"
    r"patella|calcaneus|talus|metatarsal|metacarpal|phalanx|mandible|frontal bone|carpal|cuneiform|navicular|cuboid|"
    r"coccyx|parietal|occipital bone|temporal bone|maxilla|zygomatic|sphenoid|nasal bone|capitate|hamate|lunate|scaphoid|"
    r"trapezium|trapezoid|triquetr|pisiform|costal cartilage|intervertebral dis[ck]|atlas|axis"
)
