from typing import List, Optional, Any
from pydantic import BaseModel, Field, field_validator

# --- Input Schemas ---

class UserProfileUpdateInput(BaseModel):
    name: str = Field(..., description="User's name (must not be empty)", min_length=1)
    preferences: List[str] = Field(
        default_factory=list,
        description="List of dietary preferences (e.g. ['vegan', 'gluten-free', 'vegetarian'])"
    )
    allergies: List[str] = Field(
        default_factory=list,
        description="List of food allergies (e.g. ['peanuts', 'dairy', 'shellfish'])"
    )

    @field_validator("name")
    def name_must_not_be_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("Name cannot be empty or blank whitespace.")
        return v.strip()


class RecipeSearchInput(BaseModel):
    ingredient: Optional[str] = Field(
        default="",
        description="Optional ingredient keyword to search for (e.g. 'chickpeas')"
    )
    dietary_tags: Optional[List[str]] = Field(
        default_factory=list,
        description="Optional explicit dietary tags to filter by"
    )


class GroceryListInput(BaseModel):
    items: List[str] = Field(
        ...,
        description="List of grocery item names to append to the list",
        min_length=1
    )

    @field_validator("items")
    def items_must_not_be_empty(cls, v: List[str]) -> List[str]:
        cleaned = [item.strip() for item in v if item and item.strip()]
        if not cleaned:
            raise ValueError("Items list must contain at least one non-empty string.")
        return cleaned


class ConfirmActionInput(BaseModel):
    action: str = Field(..., description="The action requiring confirmation (e.g., 'clear_grocery_list')")
    confirm: bool = Field(..., description="Set to True to confirm execution, False to cancel")


# --- Output / Response Schemas ---

class ToolResponse(BaseModel):
    status: str = Field(..., description="Status of tool execution: 'success' or 'error'")
    message: str = Field(..., description="Human-readable result or error message")
    data: Optional[Any] = Field(default=None, description="Structured output payload")
    guidance: Optional[str] = Field(
        default=None,
        description="Guided recovery instructions for the LLM if status is 'error'"
    )


def create_guided_error_response(error_type: str, message: str, guidance: str) -> str:
    """Formats a structured JSON error response instructing the LLM on recovery."""
    response = ToolResponse(
        status="error",
        message=f"[{error_type}] {message}",
        guidance=guidance
    )
    return response.model_dump_json(indent=2)
