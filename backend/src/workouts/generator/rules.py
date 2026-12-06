"""
Base de regras de treinamento (conhecimento versionado e citado).

IMPORTANTE: os números abaixo são heurísticas práticas derivadas da literatura citada,
não prescrições individuais. As faixas de séries por semana, em particular, resumem
tendências de dose-resposta e foram escolhidas de forma conservadora. Antes de publicar
para além de amigos e familiares, esta base deve ser revisada por um profissional de
educação física (REVIEW_STATUS) e as referências conferidas nas fontes originais.

Cada valor tem uma origem declarada:
  - literatura: vem de revisão, meta-análise ou posicionamento citado;
  - premissa: escolha de produto, sem respaldo direto (está marcada como tal).

Mudou uma regra? Atualize RULES_VERSION: ele é gravado em cada treino gerado.
O que mudou em relação a "2026.11-sem-filtro-queixas" está em CHANGELOG, no fim do arquivo.
"""

import re
import unicodedata
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import Literal, Optional

RULES_VERSION = "2026.12-volume-fracionado"
REVIEW_STATUS = "pendente_revisao_profissional"

Goal = Literal["hypertrophy", "strength", "fat_loss", "general_health"]
Level = Literal["beginner", "intermediate", "expert"]
LEVELS: tuple[Level, ...] = ("beginner", "intermediate", "expert")

# ---------------------------------------------------------------------------
# Referências
# ---------------------------------------------------------------------------
# REFERENCES continua sendo dict[str, str] para não quebrar quem já consome o texto.
# REFERENCE_META guarda tipo de evidência e DOI. DOI = None significa "não conferido
# nesta revisão": preencha só depois de checar na fonte original.

EvidenceKind = Literal[
    "meta-análise", "revisão sistemática", "posicionamento", "diretriz", "ensaio", "instrumento"
]


@dataclass(frozen=True)
class ReferenceMeta:
    kind: EvidenceKind
    doi: Optional[str] = None
    population_note: str = ""  # limite de generalização, quando relevante


REFERENCES: dict[str, str] = {
    "R1": (
        "Schoenfeld BJ, Ogborn D, Krieger JW. Dose-response relationship between weekly "
        "resistance training volume and increases in muscle mass: a systematic review and "
        "meta-analysis. J Sports Sci. 2017;35(11):1073-1082."
    ),
    "R2": (
        "Schoenfeld BJ, Ogborn D, Krieger JW. Effects of resistance training frequency on "
        "measures of muscle hypertrophy: a systematic review and meta-analysis. "
        "Sports Med. 2016;46(11):1689-1697."
    ),
    "R3": (
        "American College of Sports Medicine. Progression models in resistance training "
        "for healthy adults. Med Sci Sports Exerc. 2009;41(3):687-708."
    ),
    "R4": (
        "Schoenfeld BJ, Grgic J, Ogborn D, Krieger JW. Strength and hypertrophy adaptations "
        "between low- vs. high-load resistance training: a systematic review and "
        "meta-analysis. J Strength Cond Res. 2017;31(12):3508-3523."
    ),
    "R5": (
        "Schoenfeld BJ, Pope ZK, Benik FM, et al. Longer interset rest periods enhance "
        "muscle strength and hypertrophy in resistance-trained men. "
        "J Strength Cond Res. 2016;30(7):1805-1812."
    ),
    "R6": (
        "Bull FC, Al-Ansari SS, Biddle S, et al. World Health Organization 2020 guidelines "
        "on physical activity and sedentary behaviour. Br J Sports Med. 2020;54(24):1451-1462."
    ),
    "R7": (
        "Currier BS, McLeod JC, Banfield L, et al. Resistance training prescription for "
        "muscle strength and hypertrophy in healthy adults: a systematic review and "
        "Bayesian network meta-analysis. Br J Sports Med. 2023;57(18):1211-1220."
    ),
    "R8": (
        "Refalo MC, Helms ER, Trexler ET, Hamilton DL, Fyfe JJ. Influence of resistance "
        "training proximity-to-failure on skeletal muscle hypertrophy: a systematic review "
        "with meta-analysis. Sports Med. 2023;53(3):649-665."
    ),
    "R9": (
        "Schoenfeld BJ, Grgic J, Krieger J. How many times per week should a muscle be "
        "trained to maximize muscle hypertrophy? A systematic review and meta-analysis of "
        "studies examining the effects of resistance training frequency. "
        "J Sports Sci. 2019;37(11):1286-1295."
    ),
    # --- novas nesta versão ---
    "R10": (
        "Pelland JC, Remmert JF, Robinson ZP, Hinson SR, Zourdos MC. The resistance training "
        "dose response: meta-regressions exploring the effects of weekly volume and frequency "
        "on muscle hypertrophy and strength gains. Sports Med. 2026;56(2):481-505."
    ),
    "R11": (
        "Robinson ZP, Pelland JC, Remmert JF, et al. Exploring the dose-response relationship "
        "between estimated resistance training proximity to failure, strength gain, and muscle "
        "hypertrophy: a series of meta-regressions. Sports Med. 2024;54(9):2209-2231."
    ),
    "R12": (
        "Singer A, Wolf M, Generoso L, et al. Give it a rest: a systematic review with Bayesian "
        "meta-analysis on the effect of inter-set rest interval duration on muscle hypertrophy. "
        "Front Sports Act Living. 2024;6:1429789."
    ),
    "R13": (
        "Halperin I, Malleron T, Har-Nir I, et al. Accuracy in predicting repetitions to task "
        "failure in resistance exercise: a scoping review and exploratory meta-analysis. "
        "Sports Med. 2022;52(2):377-390."
    ),
    "R14": (
        "Grgic J, Schoenfeld BJ, Davies TB, Lazinica B, Krieger JW, Pedisic Z. Effect of "
        "resistance training frequency on gains in muscular strength: a systematic review and "
        "meta-analysis. Sports Med. 2018;48(5):1207-1220."
    ),
    "R15": (
        "Ralston GW, Kilgore L, Wyatt FB, Baker JS. The effect of weekly set volume on strength "
        "gain: a meta-analysis. Sports Med. 2017;47(12):2585-2601."
    ),
    "R16": (
        "Fragala MS, Cadore EL, Dorgo S, et al. Resistance training for older adults: position "
        "statement from the National Strength and Conditioning Association. "
        "J Strength Cond Res. 2019;33(8):2019-2052."
    ),
    "R17": (
        "Riebe D, Franklin BA, Thompson PD, et al. Updating ACSM's recommendations for exercise "
        "preparticipation health screening. Med Sci Sports Exerc. 2015;47(11):2473-2479."
    ),
    "R18": (
        "Warburton DER, Jamnik VK, Bredin SSD, Gledhill N. The Physical Activity Readiness "
        "Questionnaire for Everyone (PAR-Q+) and electronic Physical Activity Readiness Medical "
        "Examination (ePARmed-X+). Health Fit J Can. 2011;4(2):3-23."
    ),
    "R19": (
        "Mottola MF, Davenport MH, Ruchat SM, et al. 2019 Canadian guideline for physical "
        "activity throughout pregnancy. Br J Sports Med. 2018;52(21):1339-1346."
    ),
    "R20": (
        "Sardeli AV, Komatsu TR, Mori MA, Gáspari AF, Chacon-Mikahil MPT. Resistance training "
        "prevents muscle loss induced by caloric restriction in obese elderly individuals: a "
        "systematic review and meta-analysis. Nutrients. 2018;10(4):423."
    ),
    "R21": (
        "Kassiano W, Nunes JP, Costa B, Ribeiro AS, Schoenfeld BJ, Cyrino ES. Does varying "
        "resistance exercises promote superior muscle hypertrophy and strength gains? A "
        "systematic review. J Strength Cond Res. 2022;36(6):1753-1762."
    ),
}

REFERENCE_META: dict[str, ReferenceMeta] = {
    "R1": ReferenceMeta("meta-análise"),
    "R2": ReferenceMeta("meta-análise"),
    "R3": ReferenceMeta("posicionamento"),
    "R4": ReferenceMeta("meta-análise"),
    "R5": ReferenceMeta("ensaio", population_note="Homens treinados, amostra pequena."),
    "R6": ReferenceMeta("diretriz"),
    "R7": ReferenceMeta("meta-análise"),
    "R8": ReferenceMeta("meta-análise"),
    "R9": ReferenceMeta("meta-análise"),
    "R10": ReferenceMeta("meta-análise", doi="10.1007/s40279-025-02344-w"),
    "R11": ReferenceMeta(
        "meta-análise",
        doi="10.1007/s40279-024-02069-2",
        population_note="Análise exploratória; RIR estimado pelos autores.",
    ),
    "R12": ReferenceMeta("meta-análise", doi="10.3389/fspor.2024.1429789"),
    "R13": ReferenceMeta("meta-análise", doi="10.1007/s40279-021-01559-x"),
    "R14": ReferenceMeta("meta-análise"),
    "R15": ReferenceMeta("meta-análise"),
    "R16": ReferenceMeta("posicionamento", doi="10.1519/JSC.0000000000003230"),
    "R17": ReferenceMeta("posicionamento", doi="10.1249/MSS.0000000000000664"),
    "R18": ReferenceMeta(
        "instrumento",
        population_note=(
            "Usar a versão oficial vigente do PAR-Q+, completa e sem alterações "
            "(exigência dos autores)."
        ),
    ),
    "R19": ReferenceMeta("diretriz", doi="10.1136/bjsports-2018-100056"),
    "R20": ReferenceMeta(
        "meta-análise",
        doi="10.3390/nu10040423",
        population_note="Idosos com obesidade; extrapolar para jovens com cautela.",
    ),
    "R21": ReferenceMeta(
        "revisão sistemática",
        doi="10.1519/JSC.0000000000004258",
        population_note="Apenas homens jovens nos estudos incluídos.",
    ),
}

# ---------------------------------------------------------------------------
# Músculos
# ---------------------------------------------------------------------------

MUSCLE_LABELS: dict[str, str] = {
    "chest": "Peito",
    "lats": "Dorsais",
    "middle back": "Meio das costas",
    "shoulders": "Ombros",
    "quadriceps": "Quadríceps",
    "hamstrings": "Posteriores de coxa",
    "glutes": "Glúteos",
    "biceps": "Bíceps",
    "triceps": "Tríceps",
    "calves": "Panturrilhas",
    "abdominals": "Abdômen",
}

# Grupos treinados pelo gerador. "back" divide UMA meta entre dorsais e meio das costas.
TIER: dict[str, Literal["major", "back", "minor"]] = {
    "chest": "major",
    "shoulders": "major",
    "quadriceps": "major",
    "hamstrings": "major",
    "lats": "back",
    "middle back": "back",
    "glutes": "minor",
    "biceps": "minor",
    "triceps": "minor",
    "calves": "minor",
    "abdominals": "minor",
}

MAJOR_MUSCLES = tuple(m for m, tier in TIER.items() if tier in ("major", "back"))
BACK_MUSCLES = tuple(m for m, tier in TIER.items() if tier == "back")


def _muscle_key(value: str) -> str:
    folded = unicodedata.normalize("NFKD", value.casefold())
    without_accents = "".join(char for char in folded if not unicodedata.combining(char))
    return " ".join(re.sub(r"[-_]+", " ", without_accents).split())


_MUSCLE_ALIASES = {_muscle_key(muscle): muscle for muscle in TIER}
_MUSCLE_ALIASES.update(
    {_muscle_key(label): muscle for muscle, label in MUSCLE_LABELS.items()}
)
_MUSCLE_ALIASES.update(
    {
        "abdominais": "abdominals",
        "isquiotibiais": "hamstrings",
        "inferior das costas": "lower back",
        "lombar": "lower back",
    }
)


def normalize_muscle(muscle: str) -> str:
    """Converte nomes canônicos e localizados para a chave usada pelo gerador."""
    key = _muscle_key(muscle)
    return _MUSCLE_ALIASES.get(key, key)

# Níveis definidos pelo histórico de treino, como no posicionamento do ACSM [R3].
# O app deve perguntar o histórico, e não deixar o usuário escolher o rótulo.
LEVEL_DEFINITIONS: dict[Level, str] = {
    "beginner": "sem experiência em musculação ou parado há vários anos [R3]",
    "intermediate": "cerca de 6 meses de treino de força consistente [R3]",
    "expert": "anos de treino de força consistente [R3]",
}

# ---------------------------------------------------------------------------
# Regras por objetivo
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class GoalRules:
    label: str
    compound_reps: dict[Level, tuple[int, int]]
    isolation_reps: tuple[int, int]
    rest_compound: dict[Level, int]
    rest_isolation: int
    # Séries "duras" DIRETAS por músculo por semana. Séries indiretas (ex.: tríceps no
    # supino) são contadas à parte, com peso INDIRECT_SET_WEIGHT; ver effective_sets().
    weekly_sets_major: dict[Level, int]
    weekly_sets_minor: dict[Level, int]
    effort_cue: str
    rationale: tuple[str, ...]
    references: tuple[str, ...]
    # Dica de esforço para iniciantes (quando difere da geral).
    beginner_effort_cue: Optional[str] = None
    notes: tuple[str, ...] = field(default_factory=tuple)


GOALS: dict[Goal, GoalRules] = {
    "hypertrophy": GoalRules(
        label="Hipertrofia",
        compound_reps={"beginner": (8, 12), "intermediate": (6, 10), "expert": (6, 10)},
        isolation_reps=(10, 15),
        rest_compound={"beginner": 120, "intermediate": 150, "expert": 150},
        rest_isolation=75,
        weekly_sets_major={"beginner": 8, "intermediate": 12, "expert": 16},
        weekly_sets_minor={"beginner": 4, "intermediate": 6, "expert": 8},
        effort_cue=(
            "1 a 3 repetições em reserva (perto da falha, sem chegar nela em todas as séries)"
        ),
        beginner_effort_cue=(
            "2 a 3 repetições em reserva, priorizando a técnica enquanto aprende a "
            "estimar o próprio esforço"
        ),
        rationale=(
            "Para hipertrofia, o volume semanal de séries por músculo é um dos principais "
            "fatores ajustáveis, com retorno decrescente conforme ele aumenta; por isso a "
            "meta cresce com o nível, de cerca de 8 a 16 séries diretas por grupo "
            "principal [R1][R7][R10].",
            "A hipertrofia ocorre numa faixa ampla de cargas, desde que as séries sejam "
            "levadas perto da falha, e tende a aumentar conforme se chega mais perto dela; "
            "usamos faixas moderadas de repetições, mais baixas nos compostos e mais altas "
            "nos isoladores [R4][R8][R11].",
            "Descansar mais de 1 minuto entre séries parece trazer um pequeno benefício para "
            "a hipertrofia, e acima de cerca de 90 s as diferenças ficam pequenas; os "
            "descansos maiores nos compostos servem para manter carga e repetições nas "
            "séries seguintes [R5][R12].",
        ),
        references=("R1", "R4", "R5", "R7", "R8", "R10", "R11", "R12"),
    ),
    "strength": GoalRules(
        label="Força",
        compound_reps={"beginner": (6, 10), "intermediate": (4, 8), "expert": (3, 6)},
        isolation_reps=(8, 12),
        rest_compound={"beginner": 120, "intermediate": 180, "expert": 240},
        rest_isolation=90,
        weekly_sets_major={"beginner": 6, "intermediate": 9, "expert": 12},
        weekly_sets_minor={"beginner": 3, "intermediate": 4, "expert": 6},
        # Mudança desta versão: de "1 a 3" para "2 a 4" RIR nos compostos, porque os
        # ganhos de força parecem pouco sensíveis à proximidade da falha [R11].
        effort_cue="2 a 4 repetições em reserva, com técnica sempre limpa",
        rationale=(
            "Para força, cargas mais altas e menos repetições nos compostos aumentam a "
            "especificidade; as faixas diminuem conforme o nível, de 6-10 a 3-6 [R3][R4].",
            "Os ganhos de força mostram retorno decrescente com o volume mais cedo do que a "
            "hipertrofia, por isso as metas de séries são menores aqui [R10][R15].",
            "Treinar cada padrão de movimento com mais frequência na semana se associa a "
            "ganhos de força maiores, mesmo considerando o volume [R10][R14].",
            "Os ganhos de força parecem pouco sensíveis a quão perto da falha a série termina, "
            "então não é preciso chegar perto dela nas séries pesadas [R11].",
            "Descansos longos (2 a 4 min) nos compostos preservam a qualidade das séries "
            "pesadas [R3][R5].",
        ),
        references=("R3", "R4", "R5", "R10", "R11", "R14", "R15"),
    ),
    "fat_loss": GoalRules(
        label="Emagrecimento",
        compound_reps={"beginner": (8, 12), "intermediate": (8, 12), "expert": (8, 12)},
        isolation_reps=(12, 15),
        rest_compound={"beginner": 90, "intermediate": 90, "expert": 90},
        rest_isolation=60,
        weekly_sets_major={"beginner": 8, "intermediate": 10, "expert": 12},
        weekly_sets_minor={"beginner": 4, "intermediate": 5, "expert": 6},
        effort_cue="1 a 3 repetições em reserva",
        beginner_effort_cue="2 a 3 repetições em reserva, priorizando a técnica",
        rationale=(
            "Combinar treino de força com restrição calórica ajuda a preservar a massa magra "
            "durante a perda de peso (evidência mais forte em adultos mais velhos) [R20].",
            "Usamos volume moderado, repetições médias e descansos mais curtos, para um "
            "treino eficiente em tempo [R3][R7].",
            "A perda de gordura depende principalmente de alimentação e do gasto "
            "energético total; este app prescreve apenas o treino de força.",
        ),
        references=("R3", "R6", "R7", "R20"),
        notes=(
            "Atividade aeróbica não é prescrita pelo app; a OMS recomenda 150 a 300 min "
            "semanais de atividade moderada para adultos [R6].",
        ),
    ),
    "general_health": GoalRules(
        label="Saúde e bem-estar",
        compound_reps={"beginner": (8, 12), "intermediate": (8, 12), "expert": (8, 12)},
        isolation_reps=(10, 15),
        rest_compound={"beginner": 90, "intermediate": 90, "expert": 90},
        rest_isolation=60,
        weekly_sets_major={"beginner": 6, "intermediate": 8, "expert": 10},
        weekly_sets_minor={"beginner": 3, "intermediate": 4, "expert": 4},
        effort_cue="2 a 4 repetições em reserva",
        rationale=(
            "A OMS recomenda fortalecimento muscular dos principais grupos em pelo menos "
            "2 dias por semana; o treino cobre o corpo todo com volume moderado e "
            "esforço confortável [R6][R3].",
        ),
        references=("R3", "R6"),
        notes=(
            "Atividade aeróbica não é prescrita pelo app; a OMS recomenda 150 a 300 min "
            "semanais de atividade moderada para adultos [R6].",
        ),
    ),
}

# ---------------------------------------------------------------------------
# Notas de método (valem para todos os objetivos)
# ---------------------------------------------------------------------------

FREQUENCY_NOTE = (
    "cada grupo muscular principal é treinado pelo menos 2 vezes por semana. Para "
    "hipertrofia, com o mesmo volume semanal, a frequência muda pouco o resultado e serve "
    "principalmente para distribuir as séries; para força, frequências maiores se associam "
    "a ganhos maiores [R9][R10][R14]."
)
FREQUENCY_ONE_NOTE = (
    "nesta divisão cada grupo muscular principal é treinado cerca de 1 vez por semana, e as "
    "séries ficam concentradas em uma sessão. Com o mesmo volume semanal, as revisões "
    "indicam resultados parecidos em hipertrofia, embora 2 ou mais vezes por semana tenham "
    "se saído melhor quando o volume não é controlado [R2][R9]. Para força, mais "
    "frequência tende a ajudar [R10][R14]."
)
SPLIT_CHOICE_NOTE = (
    "Não há evidência de que um estilo de divisão supere os outros quando o volume semanal é "
    "o mesmo: a composição dos dias é uma convenção de treino, e a escolha serve à sua rotina "
    "e preferência [R9]."
)
PROGRESSION_NOTE = (
    "Progressão: quando completar todas as séries no topo da faixa de repetições, aumente "
    "a carga em cerca de 2% a 10% no treino seguinte (dupla progressão) [R3]. Se o menor "
    "incremento disponível for maior que isso (comum em halteres e isoladores), aumente "
    "primeiro as repetições e só suba a carga quando a nova carga ainda permitir ficar "
    "dentro da faixa."
)
EFFORT_CALIBRATION_NOTE = (
    "Estimar repetições em reserva é impreciso: em média as pessoas erram por cerca de 1 "
    "repetição, e acertam mais em séries com poucas repetições e mais perto do fim da "
    "série [R13]. Trate a dica de esforço como uma faixa, não como um número exato."
)
VARIATION_NOTE = (
    "Troque exercícios de forma planejada, não aleatória: mantenha os principais por um "
    "bloco de treino e varie para cobrir ângulos e regiões diferentes do músculo. Trocas "
    "muito frequentes podem atrapalhar os ganhos [R21]."
)
SAFETY_NOTE = (
    "Este treino é uma sugestão geral para adultos saudáveis e não substitui avaliação "
    "médica ou de um profissional de educação física. Dor aguda ou fora do normal é "
    "sinal para parar e buscar orientação."
)
WARMUP_NOTE = (
    "Aquecimento: 5 a 8 minutos leves e 1 a 2 séries de aproximação no primeiro exercício."
)

# ---------------------------------------------------------------------------
# Triagem pré-participação (NOVO)
# ---------------------------------------------------------------------------
# O app não deve gerar treino antes desta etapa. Usamos o PAR-Q+ oficial [R18] e a
# lógica do ACSM [R17]: histórico de atividade + sinais/sintomas ou doença conhecida
# + intensidade pretendida decidem se é preciso liberação médica antes.

MIN_AGE = 18          # premissa: o app só cobre adultos
OLDER_ADULT_AGE = 65  # premissa de corte para aplicar as considerações de [R16]

RED_FLAGS_NOTE = (
    "Não treine e procure atendimento se sentir dor ou aperto no peito, falta de ar "
    "desproporcional, tontura ou desmaio, dor que irradia com dormência, formigamento ou "
    "perda de força, ou dor forte após uma queda ou pancada recente."
)
PREGNANCY_NOTE = (
    "Atividade física na gestação é recomendada para quem não tem contraindicações, mas "
    "precisa de orientação do pré-natal; o app não gera treino para gestantes [R19]."
)
OLDER_ADULT_NOTE = (
    "Para adultos mais velhos, o treino de força é recomendado e seguro quando bem "
    "conduzido; priorize progressão gradual, técnica e exercícios de potência e "
    "equilíbrio com orientação profissional [R16]."
)


@dataclass(frozen=True)
class ScreeningResult:
    can_generate: bool
    message: str
    references: tuple[str, ...]


def screening_gate(
    age: Optional[int],
    parq_any_yes: Optional[bool],
    pregnant: bool = False,
) -> ScreeningResult:
    """Bloqueia a geração quando a triagem não permite seguir sozinho.

    parq_any_yes=None significa que a triagem não foi feita: isso bloqueia,
    nunca libera (ausência de resposta não é resposta negativa).
    """
    if age is None or age < MIN_AGE:
        return ScreeningResult(
            False, "O app gera treinos apenas para adultos (18 anos ou mais).", ()
        )
    if parq_any_yes is None:
        return ScreeningResult(
            False, "Responda o questionário de prontidão (PAR-Q+) antes de gerar o treino.",
            ("R18",),
        )
    if pregnant:
        return ScreeningResult(False, PREGNANCY_NOTE, ("R19",))
    if parq_any_yes:
        return ScreeningResult(
            False,
            "Pelo questionário, é recomendável falar com um médico ou profissional de "
            "educação física antes de começar.",
            ("R17", "R18"),
        )
    if age >= OLDER_ADULT_AGE:
        return ScreeningResult(True, OLDER_ADULT_NOTE, ("R16",))
    return ScreeningResult(True, "", ())


# ---------------------------------------------------------------------------
# Filtro de queixas por região (NOVO)
# ---------------------------------------------------------------------------
# Liga as queixas do usuário à escala interna de demanda biomecânica regional
# (projeto "Workout with AI"). A nota é ordinal e NÃO é probabilidade de lesão:
# serve apenas para reduzir a demanda sobre uma região que o usuário relatou.
# Este filtro não trata, não diagnostica e não substitui avaliação profissional.

REGIONS: tuple[str, ...] = ("shoulder", "lumbar_spine", "cervical_spine", "knee", "elbow")
REGION_LABELS: dict[str, str] = {
    "shoulder": "Ombro",
    "lumbar_spine": "Lombar",
    "cervical_spine": "Cervical",
    "knee": "Joelho",
    "elbow": "Cotovelo",
}
# Premissa (não literatura): com queixa na região, só entram exercícios com nota
# REVISADA até este valor (inclusive). Ajuste após a revisão profissional da escala.
COMPLAINT_MAX_DEMAND = 3

COMPLAINT_NOTE = (
    "Como você relatou desconforto em {regioes}, o treino evita exercícios que exigem mais "
    "dessas regiões. Isso é uma adaptação de conforto, não um tratamento: se o desconforto "
    "persistir ou piorar, procure um profissional de saúde."
)


@dataclass(frozen=True)
class RegionalDemand:
    """Uma linha da avaliação regional de um exercício."""
    region_code: str
    assessment_status: Literal["assessed", "unassessed"]
    demand_score: Optional[int]
    reviewed: bool  # True só depois da revisão humana registrada no banco


def exercise_allowed(
    demands: dict[str, RegionalDemand], complaint_regions: set[str]
) -> tuple[bool, str]:
    """Decide se um exercício pode entrar no treino de quem relatou queixas.

    Regras:
      - sem queixas: sempre permitido;
      - região com queixa e avaliação ausente, não avaliada ou não revisada: excluído
        (desconhecido não é o mesmo que baixa demanda);
      - região com queixa e nota > COMPLAINT_MAX_DEMAND: excluído.
    """
    unknown = complaint_regions - set(REGIONS)
    if unknown:
        raise ValueError(f"Regiões desconhecidas: {sorted(unknown)}")
    for region in sorted(complaint_regions):
        d = demands.get(region)
        if d is None or d.assessment_status != "assessed" or d.demand_score is None:
            return False, f"{region}: sem avaliação"
        if not d.reviewed:
            return False, f"{region}: avaliação pendente de revisão"
        if d.demand_score > COMPLAINT_MAX_DEMAND:
            return False, f"{region}: demanda {d.demand_score} acima do limite"
    return True, ""


# ---------------------------------------------------------------------------
# Volume
# ---------------------------------------------------------------------------

# Estimativas de tempo (premissas, não literatura)
WARMUP_MINUTES = 8
SECONDS_PER_SET = 40
SETUP_SECONDS_PER_EXERCISE = 60

MIN_SETS_PER_EXERCISE = 2
MAX_SETS_PER_EXERCISE = 5
MAX_WEEKLY_SETS_PER_MUSCLE = 20   # premissa: teto de segurança do gerador
MIN_BACK_SHARE = 3                # premissa: mínimo para cada metade das costas
FOCUS_EXTRA_FRACTION = 0.25
FOCUS_MIN_EXTRA = 2
VOLUME_WARNING_RATIO = 0.75

# Contagem fracionada: série indireta vale meia série para o músculo. Foi o método
# que melhor previu ganhos de hipertrofia e força na meta-regressão de [R10].
INDIRECT_SET_WEIGHT = 0.5
PRIMARY_WEIGHT = 1.0
SECONDARY_WEIGHT = INDIRECT_SET_WEIGHT

SYNERGISTS: dict[str, frozenset[str]] = {
    "chest": frozenset({"triceps", "shoulders"}),
    "shoulders": frozenset({"triceps"}),
    "lats": frozenset({"biceps", "middle back"}),
    "middle back": frozenset({"biceps", "lats", "shoulders"}),
    "quadriceps": frozenset({"glutes"}),
    "hamstrings": frozenset({"glutes"}),
    "glutes": frozenset({"hamstrings"}),
    "lower back": frozenset({"hamstrings", "glutes"}),
}


def _round_half_up(x: float) -> int:
    """round() do Python arredonda 2.5 para 2 (arredondamento bancário); aqui não."""
    return int(x + 0.5)


def _focus_extra(target: int) -> int:
    return max(FOCUS_MIN_EXTRA, _round_half_up(target * FOCUS_EXTRA_FRACTION))


def weekly_target(muscle: str, goal: Goal, level: Level, focus: bool = False) -> int:
    """Séries diretas por semana para um músculo.

    Para as costas, a meta (e o extra de foco) é calculada UMA vez para o grupo e depois
    dividida entre as partes, para que o foco nas costas não renda o dobro do extra.
    """
    rules = GOALS[goal]
    tier = TIER[muscle]
    major = rules.weekly_sets_major[level]

    if tier == "back":
        total = major + (_focus_extra(major) if focus else 0)
        n = len(BACK_MUSCLES)
        i = BACK_MUSCLES.index(muscle)
        share = total // n + (1 if i < total % n else 0)
        return min(max(MIN_BACK_SHARE, share), MAX_WEEKLY_SETS_PER_MUSCLE)

    target = major if tier == "major" else rules.weekly_sets_minor[level]
    if focus:
        target += _focus_extra(target)
    return min(target, MAX_WEEKLY_SETS_PER_MUSCLE)


def effective_sets(direct_sets: float, indirect_sets: float) -> float:
    """Volume efetivo de um músculo na semana, com contagem fracionada [R10]."""
    return direct_sets + INDIRECT_SET_WEIGHT * indirect_sets


def exercise_volume(
    primary_muscles: Iterable[str] | None,
    secondary_muscles: Iterable[str] | None,
    sets: int,
) -> dict[str, float]:
    """Distribui séries por músculos primários e sinergistas secundários curados."""
    primary = {normalize_muscle(muscle) for muscle in primary_muscles or ()}
    secondary = {normalize_muscle(muscle) for muscle in secondary_muscles or ()}
    volume = {muscle: sets * PRIMARY_WEIGHT for muscle in primary if muscle in TIER}
    allowed_secondary = set().union(*(SYNERGISTS.get(muscle, frozenset()) for muscle in primary))
    for muscle in secondary.intersection(allowed_secondary, TIER).difference(primary):
        volume[muscle] = volume.get(muscle, 0.0) + sets * SECONDARY_WEIGHT
    return volume


def effort_cue(goal: Goal, level: Level) -> str:
    rules = GOALS[goal]
    if level == "beginner" and rules.beginner_effort_cue:
        return rules.beginner_effort_cue
    return rules.effort_cue


def reference_payload(ref_id: str) -> dict[str, str | None]:
    meta = REFERENCE_META[ref_id]
    return {
        "id": ref_id,
        "text": REFERENCES[ref_id],
        "kind": meta.kind,
        "doi": meta.doi,
        "population_note": meta.population_note or None,
    }


# ---------------------------------------------------------------------------
# Pacote enviado para a IA (NOVO)
# ---------------------------------------------------------------------------

AI_INSTRUCTIONS = (
    "Use exatamente os alvos numéricos fornecidos; não os altere nem crie novos.",
    "O volume efetivo conta cada série para o músculo primário e meia série apenas para "
    "sinergistas secundários definidos pelo sistema; outros músculos secundários não contam. "
    "O servidor calcula o volume final. Considere esse método ao justificar o volume [R10].",
    "Cite apenas os IDs de referência presentes em 'references'; não invente fontes.",
    "Considere as queixas relatadas com prudência, sem tratá-las como diagnóstico ou "
    "garantir segurança.",
    "Não faça diagnóstico, não estime risco de lesão e não prometa resultados.",
    "Se algum dado necessário estiver ausente, diga o que falta em vez de supor.",
)


def ai_rules_payload(
    goal: Goal, level: Level, focus_muscles: tuple[str, ...] = ()
) -> dict:
    """Monta o bloco de regras que vai no prompt, já com os números calculados.

    A IA recebe valores prontos em vez de recalculá-los, o que evita divergência entre o
    que o código decidiu e o que o texto do treino diz.
    """
    rules = GOALS[goal]
    focus = set(focus_muscles)
    if focus & set(BACK_MUSCLES):  # foco em uma parte das costas vale para o grupo todo
        focus |= set(BACK_MUSCLES)
    notes = (
        *rules.notes,
        FREQUENCY_NOTE,
        FREQUENCY_ONE_NOTE,
        SPLIT_CHOICE_NOTE,
        *_method_notes(),
    )
    refs = sorted(
        _cited_ids((*rules.rationale, *notes, *AI_INSTRUCTIONS)) | set(rules.references),
        key=_ref_order,
    )
    return {
        "rules_version": RULES_VERSION,
        "review_status": REVIEW_STATUS,
        "goal": rules.label,
        "level": level,
        "level_definition": LEVEL_DEFINITIONS[level],
        "compound_reps": rules.compound_reps[level],
        "isolation_reps": rules.isolation_reps,
        "rest_seconds": {"compound": rules.rest_compound[level], "isolation": rules.rest_isolation},
        "effort_cue": effort_cue(goal, level),
        "weekly_direct_sets": {
            m: weekly_target(m, goal, level, m in focus) for m in TIER
        },
        "rationale": rules.rationale,
        "notes": notes,
        "instructions": AI_INSTRUCTIONS,
        "references": {ref: reference_payload(ref) for ref in refs},
    }


def _method_notes() -> tuple[str, ...]:
    return (
        PROGRESSION_NOTE, EFFORT_CALIBRATION_NOTE, VARIATION_NOTE, WARMUP_NOTE, SAFETY_NOTE,
        RED_FLAGS_NOTE,
    )


# ---------------------------------------------------------------------------
# Validação (roda na importação: falha cedo se a base ficar inconsistente)
# ---------------------------------------------------------------------------

_CITE = re.compile(r"\[(R\d+)\]")


def _ref_order(ref_id: str) -> int:
    return int(ref_id[1:])


def _cited_ids(texts) -> set[str]:
    return {m for t in texts for m in _CITE.findall(t)}


def validate_rules() -> list[str]:
    problems: list[str] = []
    if set(REFERENCES) != set(REFERENCE_META):
        problems.append("REFERENCES e REFERENCE_META têm IDs diferentes")

    all_texts = [
        *AI_INSTRUCTIONS, FREQUENCY_NOTE, FREQUENCY_ONE_NOTE, SPLIT_CHOICE_NOTE, PREGNANCY_NOTE,
        OLDER_ADULT_NOTE, *_method_notes(), *LEVEL_DEFINITIONS.values(),
    ]
    for goal, rules in GOALS.items():
        texts = (*rules.rationale, *rules.notes)
        all_texts.extend(texts)
        cited = _cited_ids(texts)
        listed = set(rules.references)
        if cited - listed:
            problems.append(
                f"{goal}: citado no texto e ausente de references: "
                f"{sorted(cited - listed)}"
            )
        if listed - cited:
            problems.append(
                f"{goal}: em references mas não citado no texto: {sorted(listed - cited)}"
            )
        for level in LEVELS:
            lo, hi = rules.compound_reps[level]
            if not 1 <= lo <= hi:
                problems.append(f"{goal}/{level}: faixa de repetições inválida")
        majors = [rules.weekly_sets_major[level] for level in LEVELS]
        if majors != sorted(majors):
            problems.append(f"{goal}: volume não cresce com o nível")

    missing = _cited_ids(all_texts) - set(REFERENCES)
    if missing:
        problems.append(f"Citações sem referência cadastrada: {sorted(missing)}")
    return problems


_problems = validate_rules()
if _problems:
    raise ValueError("Base de regras inconsistente:\n- " + "\n- ".join(_problems))


CHANGELOG = """
2026.12-volume-fracionado
- Volume semanal efetivo unificado: músculo primário = 1 série; sinergista secundário
  curado = 0,5 série [R10]. O catálogo não define sozinho quais secundários contam.

2026.11b-triagem-e-queixas
- Corrige arredondamento bancário (round(4.5) == 4): força/intermediário dava 8 séries
  de costas em vez de 9; foco em alvo 10 dava +2 em vez de +3.
- Corrige foco nas costas: o extra era somado em cada metade (+4 no total); agora é
  calculado uma vez para o grupo.
- Emagrecimento: R1 estava listada sem ser citada; troca pela R20 (preservação de massa
  magra em restrição calórica), que sustenta de fato a frase.
- Força: R7 estava listada sem ser citada; removida. Esforço passa de 1-3 para 2-4 RIR [R11].
- Hipertrofia: "principal determinante" vira "um dos principais fatores ajustáveis", com
  retorno decrescente [R10]; descanso reformulado com [R12].
- Nota de frequência separa hipertrofia e força [R10][R14].
- Novos: definição de níveis [R3], calibração de RIR [R13], variação de exercícios [R21],
  contagem fracionada de séries indiretas [R10], triagem PAR-Q+/ACSM [R17][R18],
  gestação [R19], adultos mais velhos [R16], sinais de alerta, filtro de queixas
  ligado à escala regional, pacote para a IA e validação automática.
"""
