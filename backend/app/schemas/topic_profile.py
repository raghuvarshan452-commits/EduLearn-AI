from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, ConfigDict, AliasChoices


class TopicType(str, Enum):
    HISTORICAL = "HISTORICAL"
    DEFINITION = "DEFINITION"
    CONCEPTUAL = "CONCEPTUAL"
    ALGORITHM = "ALGORITHM"
    MATHEMATICAL = "MATHEMATICAL"
    ARCHITECTURE = "ARCHITECTURE"
    PROCESS = "PROCESS"
    COMPARISON = "COMPARISON"
    APPLICATION = "APPLICATION"
    CASE_STUDY = "CASE_STUDY"
    OTHER = "OTHER"


class TopicProfile(BaseModel):
    """
    TopicProfile represents the academic classification and structural blueprint
    for an individual syllabus topic.
    """
    model_config = ConfigDict(populate_by_name=True, extra="ignore")

    topic: str
    normalized_topic: str = Field(default="", validation_alias=AliasChoices("normalized_topic", "normalizedTopic"))
    topic_type: TopicType = Field(default=TopicType.CONCEPTUAL, validation_alias=AliasChoices("topic_type", "topicType"))
    core_concepts: List[str] = Field(default_factory=list, validation_alias=AliasChoices("core_concepts", "coreConcepts"))
    supporting_concepts: List[str] = Field(default_factory=list, validation_alias=AliasChoices("supporting_concepts", "supportingConcepts"))
    important_facts: List[str] = Field(default_factory=list, validation_alias=AliasChoices("important_facts", "importantFacts"))
    expected_exam_depth: str = Field(default="Standard University Degree", validation_alias=AliasChoices("expected_exam_depth", "expectedExamDepth"))
    recommended_sections: List[str] = Field(default_factory=list, validation_alias=AliasChoices("recommended_sections", "recommendedSections"))
