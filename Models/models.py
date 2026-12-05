from typing import List, Optional, Dict, Any, Literal
from pydantic import BaseModel, Field

#/////////////////////////////////
# API BASEMODELS
#/////////////////////////////////

class NaturalQueryRequest(BaseModel):
    query: str = Field(..., description="Natural language query from the user")
    limit: int = Field(default=100, ge=1, le=100)

class ExtractedEntity(BaseModel):
    name: Optional[str] = None
    node_type: str = Field(description="Matches the node type in GRAPH_SCHEMA")
    role: Literal["target", "filter"]
    negative_intent: bool = Field(default=False, description="True if the user explicitly wants to avoid/exclude this entity")

class DiscoveryRequest(BaseModel):
    entities: List[ExtractedEntity] = Field(default_factory=list, description="List of dynamic entities extracted from query")
    limit: int = Field(default=20, ge=1, le=100)

class SearchResponse(BaseModel):
    target: str
    cypher_query: str
    parameters: Dict[str, Any]
    results: List[Dict[str, Any]]

#////////////////////
# MCP BASEMODELS
#///////////////////

class McpInput(BaseModel):
    """Input schema for the MCP tools."""
    query: str = Field(..., description="Exact same query asked from the user")
    limit: int = Field(default=20, ge=1, le=100, description="Maximum number of results to return")