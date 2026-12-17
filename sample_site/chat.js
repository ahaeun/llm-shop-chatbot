// 홈페이지의 모든 페이지에 붙는 채팅창. 각 페이지는 이 파일을 불러오기만 하면 된다
document.body.insertAdjacentHTML("beforeend", `
<button id="open">상담하기</button>
<section id="chat" aria-label="상담 채팅" hidden>
  <div id="top"><span>AI 상담원</span><button id="close">닫기</button></div>
  <div id="log" aria-live="polite">
    <div class="msg bot">안녕하세요. AI 상담원입니다. 상품, 재고, 배송에 대해 물어보세요. 답변에 틀린 내용이 있을 수 있습니다.</div>
  </div>
  <form id="form">
    <input id="text" maxlength="300" autocomplete="off" placeholder="예: 혈압계 재고 있어요?" aria-label="질문">
    <button id="send">보내기</button>
  </form>
</section>`);

const $ = (id) => document.getElementById(id);

$("open").onclick = () => { $("chat").hidden = false; $("open").hidden = true; $("text").focus(); };
$("close").onclick = () => { $("chat").hidden = true; $("open").hidden = false; $("open").focus(); };

function addMessage(kind, text) {
  const div = document.createElement("div");
  div.className = "msg " + kind;
  div.textContent = text;   // innerHTML을 쓰면 글에 섞인 코드가 실행될 수 있다
  $("log").append(div);
  $("log").scrollTop = $("log").scrollHeight;
  return div;
}

$("form").onsubmit = async (event) => {
  event.preventDefault();   // 페이지가 새로고침되는 것을 막는다
  const text = $("text").value.trim();
  if (!text || $("send").disabled) return;

  addMessage("me", text);
  $("text").value = "";
  $("send").disabled = true;
  const waiting = addMessage("bot", "확인하고 있습니다. 최대 1분쯤 걸릴 수 있어요…");

  try {
    // 질문을 서버로 보내고 답변을 기다린다
    const response = await fetch("/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text }),
    });
    const data = await response.json();
    waiting.remove();
    if (response.ok) addMessage("bot", data.answer);
    else addMessage("error", response.status === 503 ? data.detail : "질문을 처리하지 못했습니다.");
  } catch {
    waiting.remove();
    addMessage("error", "서버에 연결할 수 없습니다.");
  }
  $("send").disabled = false;
  $("text").focus();
};
