import logging

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlmodel import Session, select

from app.database import get_session
from app.models import ChatConversation, User
from app.schemas import ChatConversationOut, ChatUpsertRequest
from app.services.auth import get_current_user

router = APIRouter(prefix="/api/chats", tags=["chats"])
logger = logging.getLogger(__name__)


def _conversation_response(
    conversation: ChatConversation,
) -> ChatConversationOut:
    return ChatConversationOut(
        id=conversation.id,
        title=conversation.title,
        pinned=conversation.pinned,
        saved=conversation.saved,
        timestamp=conversation.timestamp,
        messages=conversation.messages,
    )


@router.get("", response_model=list[ChatConversationOut])
def list_chats(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> list[ChatConversationOut]:
    conversations = session.exec(
        select(ChatConversation)
        .where(ChatConversation.user_id == user.id)
        .order_by(ChatConversation.timestamp.desc())
    ).all()
    return [_conversation_response(conversation) for conversation in conversations]


@router.put(
    "/{conversation_id}",
    response_model=ChatConversationOut,
)
def save_chat(
    conversation_id: str,
    request: ChatUpsertRequest,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> ChatConversationOut:
    if not conversation_id or len(conversation_id) > 128:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Invalid conversation ID.",
        )

    conversation = session.get(ChatConversation, conversation_id)
    if conversation is not None and conversation.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")

    if conversation is None:
        conversation = ChatConversation(
            id=conversation_id,
            user_id=user.id,
            title=request.title,
            pinned=request.pinned,
            saved=request.saved,
            timestamp=request.timestamp,
            messages=[message.model_dump() for message in request.messages],
        )
    else:
        conversation.title = request.title
        conversation.pinned = request.pinned
        conversation.saved = request.saved
        conversation.timestamp = request.timestamp
        conversation.messages = [
            message.model_dump() for message in request.messages
        ]

    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return _conversation_response(conversation)


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chat(
    conversation_id: str,
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    conversation = session.get(ChatConversation, conversation_id)
    if conversation is None or conversation.user_id != user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat not found.")
    session.delete(conversation)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_all_chats(
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
) -> Response:
    conversations = session.exec(
        select(ChatConversation).where(ChatConversation.user_id == user.id)
    ).all()
    for conversation in conversations:
        session.delete(conversation)
    session.commit()
    logger.info(
        "User cleared chat history (user_id=%s, chats=%d)",
        user.id,
        len(conversations),
    )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
