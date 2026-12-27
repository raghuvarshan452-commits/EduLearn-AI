from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, ConfigDict, AliasChoices

class DefinitionItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    term: str
    definition: str
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")
    source_ref: Optional[str] = Field(default=None, alias="sourceRef")

class ApprovedQuestion(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    question: str
    marks: str = "2 Marks"  # 2 Marks, 3-5 Marks, 10-15 Marks
    topic_id: Optional[str] = None
    concept_id: str = "core_concept"
    evidence_ids: List[str] = Field(default_factory=list, alias="evidenceIds")
    relevance_score: float = Field(default=1.0, alias="relevanceScore")

class GeneratedAnswer(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    question: str
    answer: str
    marks: str = "2 Marks"
    source_based_points: List[str] = Field(default_factory=list, alias="sourceBasedPoints")
    ai_enriched_points: List[str] = Field(default_factory=list, alias="aiEnrichedPoints")
    source_references: List[Dict[str, Any]] = Field(default_factory=list, alias="sourceReferences")
    completeness_score: float = Field(default=1.0, alias="completenessScore")

class TwoMarkQuestion(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    question: str
    answer: str
    importance: str = "HIGH"
    frequency: Optional[str] = None
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")
    source_based_points: List[str] = Field(default_factory=list, alias="sourceBasedPoints")
    ai_enriched_points: List[str] = Field(default_factory=list, alias="aiEnrichedPoints")
    source_references: List[Dict[str, Any]] = Field(default_factory=list, alias="sourceReferences")
    completeness_score: float = Field(default=1.0, alias="completenessScore")

class ShortAnswer(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    question: str
    answer: Optional[str] = None
    importance: str = "HIGH"
    introduction: Optional[str] = None
    key_points: List[str] = Field(default_factory=list, alias="keyPoints")
    example: Optional[str] = None
    marks: str = "3-5 Marks"
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")
    source_based_points: List[str] = Field(default_factory=list, alias="sourceBasedPoints")
    ai_enriched_points: List[str] = Field(default_factory=list, alias="aiEnrichedPoints")
    source_references: List[Dict[str, Any]] = Field(default_factory=list, alias="sourceReferences")
    completeness_score: float = Field(default=1.0, alias="completenessScore")

class LongAnswer(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    question: str
    answer: Optional[str] = None
    structure: List[str] = Field(default_factory=list)
    introduction: Optional[str] = None
    core_concept: Optional[str] = None
    characteristics_or_components: List[str] = Field(default_factory=list, alias="characteristicsOrComponents")
    working_or_process: Optional[str] = Field(default=None, alias="workingOrProcess")
    examples: List[str] = Field(default_factory=list)
    advantages: List[str] = Field(default_factory=list)
    disadvantages: List[str] = Field(default_factory=list)
    applications: List[str] = Field(default_factory=list)
    conclusion: Optional[str] = None
    marks: str = "10-15 Marks"
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")
    full_answer_markdown: Optional[str] = None
    source_based_points: List[str] = Field(default_factory=list, alias="sourceBasedPoints")
    ai_enriched_points: List[str] = Field(default_factory=list, alias="aiEnrichedPoints")
    source_references: List[Dict[str, Any]] = Field(default_factory=list, alias="sourceReferences")
    completeness_score: float = Field(default=1.0, alias="completenessScore")

class KeyConceptItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    title: str
    explanation: str
    points: List[str] = Field(default_factory=list)
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")

class FormulaOrRelationship(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    name: str
    formula: str
    explanation: Optional[str] = None
    context: Optional[str] = None
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")

class ComparisonItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    title: str
    concept_a: str = Field(default="", alias="conceptA")
    concept_b: str = Field(default="", alias="conceptB")
    rows: List[Dict[str, str]] = Field(default_factory=list)
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")

class ProcessItem(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    name: str
    steps: List[str] = Field(default_factory=list)
    outcome: Optional[str] = None
    source_status: str = Field(default="SOURCE_VERIFIED", alias="sourceStatus")

class QuickRecallPoint(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")
    topic_headline: str = Field(alias="topicHeadline", default="")
    arrow_flow: Optional[str] = Field(default=None, alias="arrowFlow")
    must_remember_bullets: List[str] = Field(default_factory=list, alias="mustRememberBullets")

class StructuredKnowledge(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    subject: str = Field(default="", validation_alias=AliasChoices("subject", "subject_name"))
    topic: str = Field(default="", validation_alias=AliasChoices("topic", "topic_name"))
    raw_topic_name: Optional[str] = Field(default=None, validation_alias=AliasChoices("raw_topic_name", "rawTopicName"))
    unit_name: Optional[str] = Field(default=None, validation_alias=AliasChoices("unit_name", "unitName"))
    overview: str = ""

    key_concepts: List[KeyConceptItem] = Field(default_factory=list, validation_alias=AliasChoices("key_concepts", "keyConcepts"))
    important_definitions: List[DefinitionItem] = Field(default_factory=list, validation_alias=AliasChoices("important_definitions", "importantDefinitions", "definitions"))
    two_mark_questions: List[TwoMarkQuestion] = Field(default_factory=list, validation_alias=AliasChoices("two_mark_questions", "twoMarkQuestions"))
    short_answers: List[ShortAnswer] = Field(default_factory=list, validation_alias=AliasChoices("short_answers", "shortAnswers"))
    long_answers: List[LongAnswer] = Field(default_factory=list, validation_alias=AliasChoices("long_answers", "longAnswers"))
    formulas: List[FormulaOrRelationship] = Field(default_factory=list)
    comparisons: List[ComparisonItem] = Field(default_factory=list)
    processes: List[ProcessItem] = Field(default_factory=list)
    examples: List[str] = Field(default_factory=list)
    advantages: List[str] = Field(default_factory=list)
    disadvantages: List[str] = Field(default_factory=list)
    applications: List[str] = Field(default_factory=list)
    exam_tips: List[str] = Field(default_factory=list, validation_alias=AliasChoices("exam_tips", "examTips"))
    source_references: List[Dict[str, Any]] = Field(default_factory=list, validation_alias=AliasChoices("source_references", "sourceReferences"))
    ai_enriched_content: List[str] = Field(default_factory=list, validation_alias=AliasChoices("ai_enriched_content", "aiEnrichedContent"))
    quick_recall_points: List[QuickRecallPoint] = Field(default_factory=list, validation_alias=AliasChoices("quick_recall_points", "quickRecallPoints"))
    has_source_material: bool = True
    has_ai_enrichment: bool = False

    @property
    def definitions(self) -> List[DefinitionItem]:
        return self.important_definitions

    @property
    def subject_name(self) -> str:
        return self.subject

    @property
    def topic_name(self) -> str:
        return self.topic

