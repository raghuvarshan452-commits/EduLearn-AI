from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, ConfigDict, AliasChoices
from app.schemas.topic_profile import TopicProfile, TopicType
from app.schemas.exam_notes import (
    DefinitionItem,
    ApprovedQuestion,
    GeneratedAnswer,
    TwoMarkQuestion,
    ShortAnswer,
    LongAnswer,
    KeyConceptItem,
    FormulaOrRelationship,
    ComparisonItem,
    ProcessItem,
    QuickRecallPoint
)

class TopicKnowledge(BaseModel):
    """
    MasterTopicKnowledge / TopicKnowledge:
    Dynamic academic knowledge container adapting strictly to the selected topic's TopicProfile.
    Only fields relevant to the topic type are populated.
    """
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    subject: str = Field(default="", validation_alias=AliasChoices("subject", "subject_name"))
    unit: Optional[str] = Field(default=None, validation_alias=AliasChoices("unit", "unit_name", "unitName"))
    topic: str = Field(default="", validation_alias=AliasChoices("topic", "topic_name", "topicName"))
    raw_topic_name: Optional[str] = Field(default=None, validation_alias=AliasChoices("raw_topic_name", "rawTopicName"))
    topic_scope: str = Field(default="", validation_alias=AliasChoices("topic_scope", "topicScope"))
    topic_type: str = Field(default="CONCEPTUAL", validation_alias=AliasChoices("topic_type", "topicType"))
    profile: Optional[TopicProfile] = None

    overview: str = ""
    core_concepts: List[str] = Field(default_factory=list, validation_alias=AliasChoices("core_concepts", "coreConcepts"))
    key_concepts: List[KeyConceptItem] = Field(default_factory=list, validation_alias=AliasChoices("key_concepts", "keyConcepts"))
    important_definitions: List[DefinitionItem] = Field(default_factory=list, validation_alias=AliasChoices("important_definitions", "importantDefinitions", "definitions"))
    important_facts: List[str] = Field(default_factory=list, validation_alias=AliasChoices("important_facts", "importantFacts"))
    
    # Adaptive domain-specific fields
    dates: List[Dict[str, str]] = Field(default_factory=list)
    timeline: List[Dict[str, str]] = Field(default_factory=list)
    people: List[Dict[str, str]] = Field(default_factory=list)
    technologies: List[Dict[str, str]] = Field(default_factory=list)
    causes: List[str] = Field(default_factory=list)
    effects: List[str] = Field(default_factory=list)
    relationships: List[Dict[str, str]] = Field(default_factory=list)
    processes: List[ProcessItem] = Field(default_factory=list)
    algorithms: List[Dict[str, Any]] = Field(default_factory=list)
    formulas: List[FormulaOrRelationship] = Field(default_factory=list)
    comparisons: List[ComparisonItem] = Field(default_factory=list)
    examples: List[str] = Field(default_factory=list)
    advantages: List[str] = Field(default_factory=list)
    disadvantages: List[str] = Field(default_factory=list)
    limitations: List[str] = Field(default_factory=list)
    applications: List[str] = Field(default_factory=list)
    common_mistakes: List[str] = Field(default_factory=list, validation_alias=AliasChoices("common_mistakes", "commonMistakes"))
    exam_focus: List[str] = Field(default_factory=list, validation_alias=AliasChoices("exam_focus", "examFocus"))
    historical_development: Optional[Dict[str, Any]] = Field(default=None, validation_alias=AliasChoices("historical_development", "historicalDevelopment"))

    # University Assessment Elements
    approved_questions: List[ApprovedQuestion] = Field(default_factory=list, validation_alias=AliasChoices("approved_questions", "approvedQuestions"))
    generated_answers: List[GeneratedAnswer] = Field(default_factory=list, validation_alias=AliasChoices("generated_answers", "generatedAnswers"))
    two_mark_questions: List[TwoMarkQuestion] = Field(default_factory=list, validation_alias=AliasChoices("two_mark_questions", "twoMarkQuestions"))
    short_answers: List[ShortAnswer] = Field(default_factory=list, validation_alias=AliasChoices("short_answers", "shortAnswers"))
    long_answers: List[LongAnswer] = Field(default_factory=list, validation_alias=AliasChoices("long_answers", "longAnswers"))
    exam_tips: List[str] = Field(default_factory=list, validation_alias=AliasChoices("exam_tips", "examTips"))
    quick_recall_points: List[QuickRecallPoint] = Field(default_factory=list, validation_alias=AliasChoices("quick_recall_points", "quickRecallPoints"))

    # Provenance and Grounding
    source_evidence: List[str] = Field(default_factory=list, validation_alias=AliasChoices("source_evidence", "sourceEvidence"))
    ai_enrichment: List[str] = Field(default_factory=list, validation_alias=AliasChoices("ai_enrichment", "aiEnrichment"))
    source_grounded_content: List[str] = Field(default_factory=list, validation_alias=AliasChoices("source_grounded_content", "sourceGroundedContent"))
    ai_enriched_content: List[str] = Field(default_factory=list, validation_alias=AliasChoices("ai_enriched_content", "aiEnrichedContent"))
    source_references: List[Dict[str, Any]] = Field(default_factory=list, validation_alias=AliasChoices("source_references", "sourceReferences"))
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


# Alias for academic composer
MasterTopicKnowledge = TopicKnowledge
