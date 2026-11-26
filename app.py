from datetime import datetime
import mysql.connector
from flask import Flask, render_template, request, redirect, session
from database import get_db
from icons import icon, category_icon, carrot_logo

app = Flask(__name__)
app.secret_key = "carrot-market-secret"   # 로그인 세션(session) 사용에 필요

# 템플릿에서 {{ icon('heart') }}, {{ category_icon('도서') }}, {{ carrot_logo() }} 로 SVG 아이콘 사용
app.jinja_env.globals.update(icon=icon, category_icon=category_icon, carrot_logo=carrot_logo)


# ---------------- 화면 표시용 필터 ----------------
@app.template_filter("ago")
def ago(dt):
    """'3분 전', '2일 전' 처럼 표시"""
    sec = int((datetime.now() - dt).total_seconds())
    if sec < 60:
        return "방금 전"
    if sec < 3600:
        return f"{sec // 60}분 전"
    if sec < 86400:
        return f"{sec // 3600}시간 전"
    if sec < 86400 * 30:
        return f"{sec // 86400}일 전"
    return dt.strftime("%Y.%m.%d")


@app.template_filter("won")
def won(price):
    """0원은 '나눔', 나머지는 '12,000원'"""
    return "나눔" if price == 0 else f"{int(price):,}원"


# 세션에 남아있는 user_id가 현재 DB에 없으면(DB를 새로 만든 경우 등) 로그아웃 처리
@app.before_request
def check_session_user():
    if "user_id" in session:
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM Users WHERE user_id=%s", (session["user_id"],))
        exists = cursor.fetchone()
        cursor.close()
        conn.close()
        if not exists:
            session.clear()


# 판매글 카드 목록에 공통으로 쓰는 SELECT (관심 수, 채팅 수, 대표 이미지 포함)
POST_LIST_SQL = """SELECT p.*, u.nickname, n.city, n.district, c.category_name,
                          (SELECT COUNT(*) FROM Likes l WHERE l.post_id = p.post_id) AS like_cnt,
                          (SELECT COUNT(*) FROM Chat_Room r WHERE r.post_id = p.post_id) AS chat_cnt,
                          (SELECT image_url FROM Item_Image i WHERE i.post_id = p.post_id LIMIT 1) AS thumb
                   FROM Item_Post p
                   JOIN Users u ON p.writer_id = u.user_id
                   JOIN Neighborhood n ON p.neighborhood_id = n.neighborhood_id
                   JOIN Category c ON p.category_id = c.category_id"""

ORDER_POPULAR = " ORDER BY like_cnt DESC, chat_cnt DESC, p.created_at DESC"
ORDER_RECENT = " ORDER BY p.created_at DESC"


# ---------------- 메인 ----------------
@app.route("/")
def home():
    neighborhood_id = request.args.get("neighborhood_id")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    where = " WHERE p.neighborhood_id=%s" if neighborhood_id else ""
    params = (neighborhood_id,) if neighborhood_id else ()

    cursor.execute(POST_LIST_SQL + where + ORDER_POPULAR + " LIMIT 8", params)
    popular = cursor.fetchall()

    cursor.execute(POST_LIST_SQL + where + ORDER_RECENT + " LIMIT 8", params)
    recent = cursor.fetchall()

    cursor.execute("SELECT * FROM Category")
    categories = cursor.fetchall()
    cursor.execute("SELECT * FROM Neighborhood")
    neighborhoods = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template("index.html", popular=popular, recent=recent,
                           categories=categories, neighborhoods=neighborhoods,
                           neighborhood_id=int(neighborhood_id) if neighborhood_id else None)


# ---------------- 검색 / 전체 목록 ----------------
@app.route("/search")
def search():
    keyword = request.args.get("keyword", "").strip()
    category_id = request.args.get("category_id")
    neighborhood_id = request.args.get("neighborhood_id")
    sort = request.args.get("sort", "recent")

    where, params = [], []
    if keyword:
        where.append("(p.title LIKE %s OR n.district LIKE %s)")
        params += [f"%{keyword}%", f"%{keyword}%"]
    if category_id:
        where.append("p.category_id=%s")
        params.append(category_id)
    if neighborhood_id:
        where.append("p.neighborhood_id=%s")
        params.append(neighborhood_id)

    sql = POST_LIST_SQL
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += ORDER_POPULAR if sort == "popular" else ORDER_RECENT

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(sql, params)
    posts = cursor.fetchall()
    cursor.execute("SELECT * FROM Category")
    categories = cursor.fetchall()
    cursor.close()
    conn.close()

    if keyword:
        title = f"'{keyword}' 검색 결과"
    elif category_id:
        title = next((c["category_name"] for c in categories if str(c["category_id"]) == category_id), "카테고리")
    else:
        title = "인기매물" if sort == "popular" else "방금 올라온 매물"
    return render_template("search.html", posts=posts, categories=categories, title=title,
                           keyword=keyword, sort=sort,
                           category_id=int(category_id) if category_id else None)


# ---------------- 회원가입 (1단계: 정보 입력 -> 2단계: 동네 인증) ----------------
@app.route("/register", methods=["GET", "POST"])
def register():
    if request.method == "POST":
        form = request.form
        if form["password"] != form["password_confirm"]:
            return render_template("register.html", error="비밀번호가 서로 달라요.", form=form)

        # 아이디/닉네임/전화번호 중복 확인 (UNIQUE 제약)
        conn = get_db()
        cursor = conn.cursor()
        cursor.execute("SELECT 1 FROM Users WHERE user_id=%s OR nickname=%s OR phone=%s",
                       (form["user_id"], form["nickname"], form["phone"]))
        dup = cursor.fetchone()
        cursor.close()
        conn.close()
        if dup:
            return render_template("register.html", error="이미 사용 중인 아이디, 닉네임 또는 전화번호예요.", form=form)

        # 동네 인증을 마쳐야 가입이 완료되므로 입력값은 세션에 잠시 보관 (데모용: 비밀번호 그대로 저장)
        session["pending_user"] = {
            "user_id": form["user_id"],
            "password": form["password"],
            "nickname": form["nickname"],
            "name": form["name"],
            "birthday": form["birthday"],
            "phone": form["phone"],
        }
        return redirect("/verify")

    return render_template("register.html", form={})


# ---------------- 동네 인증 ----------------
@app.route("/verify", methods=["GET", "POST"])
def verify():
    pending = session.get("pending_user")      # 회원가입 중인 사용자
    if not pending and "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":
        neighborhood_id = int(request.form["neighborhood_id"])

        if pending:
            # 회원가입 완료: 인증한 동네로 사용자 생성
            sql = """INSERT INTO Users (user_id, password, nickname, name, birthday, phone, neighborhood_id)
                     VALUES (%s, %s, %s, %s, %s, %s, %s)"""
            cursor.execute(sql, (pending["user_id"], pending["password"], pending["nickname"], pending["name"],
                                 pending["birthday"], pending["phone"], neighborhood_id))
            session.pop("pending_user")
            session["user_id"] = pending["user_id"]
            session["nickname"] = pending["nickname"]
        else:
            # 기존 사용자: 동네 다시 인증(동네 변경)
            cursor.execute("UPDATE Users SET neighborhood_id=%s WHERE user_id=%s",
                           (neighborhood_id, session["user_id"]))
        conn.commit()
        cursor.close()
        conn.close()

        session["neighborhood_id"] = neighborhood_id
        return redirect("/")

    cursor.execute("SELECT * FROM Neighborhood ORDER BY province, city, district")
    neighborhoods = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("verify.html", neighborhoods=neighborhoods, pending=pending,
                           current_id=session.get("neighborhood_id"))


# ---------------- 로그인 ----------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        user_id = request.form["user_id"]
        password = request.form["password"]

        conn = get_db()
        cursor = conn.cursor(dictionary=True)
        sql = "SELECT * FROM Users WHERE user_id=%s AND password=%s"
        cursor.execute(sql, (user_id, password))
        user = cursor.fetchone()                # a row, or None
        cursor.close()
        conn.close()

        if not user:
            return render_template("login.html", error="아이디 또는 비밀번호가 올바르지 않아요.")

        session.pop("pending_user", None)
        session["user_id"] = user["user_id"]
        session["nickname"] = user["nickname"]
        session["neighborhood_id"] = user["neighborhood_id"]
        return redirect("/")

    return render_template("login.html")


@app.route("/logout")
def logout():
    session.clear()
    return redirect("/")


# ---------------- 판매글 ----------------
@app.route("/post/write", methods=["GET", "POST"])
def post_write():
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    if request.method == "POST":
        title = request.form["title"]
        price = int(request.form["price"])
        contents = request.form.get("contents")
        category_id = int(request.form["category_id"])
        image_urls = request.form.get("image_urls", "")

        sql = """INSERT INTO Item_Post (title, price, contents, writer_id, neighborhood_id, category_id)
                 VALUES (%s, %s, %s, %s, %s, %s)"""
        cursor.execute(sql, (title, price, contents, session["user_id"],
                             session["neighborhood_id"], category_id))
        post_id = cursor.lastrowid

        # 다중값 속성 image_url -> Item_Image (한 줄에 하나씩)
        for url in set(u.strip() for u in image_urls.splitlines() if u.strip()):
            cursor.execute("INSERT INTO Item_Image (post_id, image_url) VALUES (%s, %s)", (post_id, url))

        conn.commit()
        cursor.close()
        conn.close()
        return redirect(f"/post/{post_id}")

    cursor.execute("SELECT * FROM Category")
    categories = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("post_write.html", categories=categories)


@app.route("/post/<int:post_id>")
def post_detail(post_id):
    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    sql = """SELECT p.*, u.nickname, n.province, n.city, n.district, c.category_name
             FROM Item_Post p
             JOIN Users u ON p.writer_id = u.user_id
             JOIN Neighborhood n ON p.neighborhood_id = n.neighborhood_id
             JOIN Category c ON p.category_id = c.category_id
             WHERE p.post_id=%s"""
    cursor.execute(sql, (post_id,))
    post = cursor.fetchone()
    if not post:
        cursor.close()
        conn.close()
        return "존재하지 않는 게시글입니다."

    cursor.execute("SELECT image_url FROM Item_Image WHERE post_id=%s", (post_id,))
    images = cursor.fetchall()

    cursor.execute("SELECT COUNT(*) AS cnt FROM Likes WHERE post_id=%s", (post_id,))
    like_cnt = cursor.fetchone()["cnt"]

    liked = False
    if "user_id" in session:
        cursor.execute("SELECT * FROM Likes WHERE user_id=%s AND post_id=%s",
                       (session["user_id"], post_id))
        liked = cursor.fetchone() is not None

    # 판매자에게는 이 글로 생성된 채팅방 목록을 보여줌
    cursor.execute("""SELECT r.room_id, r.title, u.nickname AS buyer
                      FROM Chat_Room r
                      JOIN Participate_In pi ON r.room_id = pi.room_id AND pi.roles = 'buyer'
                      JOIN Users u ON pi.user_id = u.user_id
                      WHERE r.post_id=%s""", (post_id,))
    rooms = cursor.fetchall()

    # 판매자의 다른 판매글
    cursor.execute(POST_LIST_SQL + " WHERE p.writer_id=%s AND p.post_id<>%s" + ORDER_RECENT + " LIMIT 4",
                   (post["writer_id"], post_id))
    others = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template("post_detail.html", post=post, images=images,
                           like_cnt=like_cnt, liked=liked, rooms=rooms, others=others)


@app.route("/post/<int:post_id>/status", methods=["POST"])
def post_status(post_id):
    status = request.form["status"]
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE Item_Post SET status=%s WHERE post_id=%s AND writer_id=%s",
                   (status, post_id, session.get("user_id")))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(f"/post/{post_id}")


@app.route("/post/<int:post_id>/delete", methods=["POST"])
def post_delete(post_id):
    conn = get_db()
    cursor = conn.cursor()
    # Chat_Room -> Item_Post 는 CASCADE가 없으므로 채팅방부터 삭제
    cursor.execute("""DELETE r FROM Chat_Room r JOIN Item_Post p ON r.post_id = p.post_id
                      WHERE p.post_id=%s AND p.writer_id=%s""", (post_id, session.get("user_id")))
    cursor.execute("DELETE FROM Item_Post WHERE post_id=%s AND writer_id=%s",
                   (post_id, session.get("user_id")))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect("/")


@app.route("/post/<int:post_id>/like", methods=["POST"])
def post_like(post_id):
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM Likes WHERE user_id=%s AND post_id=%s", (session["user_id"], post_id))
    if cursor.fetchone():
        cursor.execute("DELETE FROM Likes WHERE user_id=%s AND post_id=%s", (session["user_id"], post_id))
    else:
        cursor.execute("INSERT INTO Likes (user_id, post_id) VALUES (%s, %s)", (session["user_id"], post_id))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(f"/post/{post_id}")


# ---------------- 채팅 ----------------
# 내가 참여한 채팅방 목록: 상대방 닉네임/동네, 상품 사진, 마지막 메시지
MY_ROOMS_SQL = """SELECT r.room_id, r.title, r.created_at, other.nickname AS other_name, n.district AS other_district,
                         (SELECT image_url FROM Item_Image i WHERE i.post_id = r.post_id LIMIT 1) AS thumb,
                         (SELECT contents FROM Chat_Message m WHERE m.room_id = r.room_id
                          ORDER BY msg_no DESC LIMIT 1) AS last_msg,
                         (SELECT sent_at FROM Chat_Message m WHERE m.room_id = r.room_id
                          ORDER BY msg_no DESC LIMIT 1) AS last_at
                  FROM Participate_In me
                  JOIN Chat_Room r ON me.room_id = r.room_id
                  JOIN Participate_In op ON op.room_id = r.room_id AND op.user_id <> me.user_id
                  JOIN Users other ON op.user_id = other.user_id
                  JOIN Neighborhood n ON other.neighborhood_id = n.neighborhood_id
                  WHERE me.user_id=%s
                  ORDER BY COALESCE(last_at, r.created_at) DESC"""


@app.route("/chat")
def chat_list():
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)
    cursor.execute(MY_ROOMS_SQL, (session["user_id"],))
    my_rooms = cursor.fetchall()
    cursor.close()
    conn.close()
    return render_template("chat.html", my_rooms=my_rooms, room=None)


@app.route("/chat/start/<int:post_id>", methods=["POST"])
def chat_start(post_id):
    if "user_id" not in session:
        return redirect("/login")
    buyer_id = session["user_id"]

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    # 이미 이 글에 대해 내가 구매자로 참여한 채팅방이 있으면 그 방으로 이동
    cursor.execute("""SELECT r.room_id FROM Chat_Room r
                      JOIN Participate_In pi ON r.room_id = pi.room_id
                      WHERE r.post_id=%s AND pi.user_id=%s AND pi.roles='buyer'""", (post_id, buyer_id))
    room = cursor.fetchone()
    if room:
        cursor.close()
        conn.close()
        return redirect(f"/chat/{room['room_id']}")

    cursor.execute("SELECT title, writer_id FROM Item_Post WHERE post_id=%s", (post_id,))
    post = cursor.fetchone()
    if post["writer_id"] == buyer_id:
        cursor.close()
        conn.close()
        return "본인 글에는 채팅을 시작할 수 없습니다."

    cursor.execute("INSERT INTO Chat_Room (title, post_id) VALUES (%s, %s)", (post["title"], post_id))
    room_id = cursor.lastrowid
    cursor.execute("INSERT INTO Participate_In (user_id, room_id, roles) VALUES (%s, %s, 'buyer')",
                   (buyer_id, room_id))
    cursor.execute("INSERT INTO Participate_In (user_id, room_id, roles) VALUES (%s, %s, 'seller')",
                   (post["writer_id"], room_id))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(f"/chat/{room_id}")


@app.route("/chat/<int:room_id>", methods=["GET", "POST"])
def chat_room(room_id):
    if "user_id" not in session:
        return redirect("/login")

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    # 참여자만 접근 가능
    cursor.execute("SELECT * FROM Participate_In WHERE room_id=%s AND user_id=%s",
                   (room_id, session["user_id"]))
    if not cursor.fetchone():
        cursor.close()
        conn.close()
        return "채팅방 참여자가 아닙니다."

    if request.method == "POST":
        contents = request.form["contents"]
        # 약한 개체: room_id 안에서 msg_no를 1씩 증가
        cursor.execute("SELECT COALESCE(MAX(msg_no), 0) + 1 AS next_no FROM Chat_Message WHERE room_id=%s",
                       (room_id,))
        msg_no = cursor.fetchone()["next_no"]
        cursor.execute("""INSERT INTO Chat_Message (room_id, msg_no, contents, sender_id)
                          VALUES (%s, %s, %s, %s)""", (room_id, msg_no, contents, session["user_id"]))
        conn.commit()
        cursor.close()
        conn.close()
        return redirect(f"/chat/{room_id}")

    cursor.execute("""SELECT r.*, p.title AS post_title, p.price, p.status AS post_status,
                             (SELECT image_url FROM Item_Image i WHERE i.post_id = p.post_id LIMIT 1) AS thumb
                      FROM Chat_Room r JOIN Item_Post p ON r.post_id = p.post_id
                      WHERE r.room_id=%s""", (room_id,))
    room = cursor.fetchone()

    cursor.execute("""SELECT m.*, u.nickname FROM Chat_Message m
                      JOIN Users u ON m.sender_id = u.user_id
                      WHERE m.room_id=%s ORDER BY m.msg_no""", (room_id,))
    messages = cursor.fetchall()

    cursor.execute("SELECT * FROM Appointment WHERE room_id=%s", (room_id,))
    appt = cursor.fetchone()

    cursor.execute(MY_ROOMS_SQL, (session["user_id"],))
    my_rooms = cursor.fetchall()
    current = next(r for r in my_rooms if r["room_id"] == room_id)   # 상대방 정보

    cursor.close()
    conn.close()
    return render_template("chat.html", room=room, messages=messages, appt=appt,
                           my_rooms=my_rooms, current=current)


# ---------------- 거래 약속 ----------------
@app.route("/chat/<int:room_id>/appointment", methods=["POST"])
def appointment(room_id):
    place = request.form["place"]
    meet_time = request.form["meet_time"]
    status = request.form.get("status", "예정")

    conn = get_db()
    cursor = conn.cursor()
    # 채팅방당 약속은 하나 (UQ_Appointment_room) -> 있으면 수정, 없으면 생성
    sql = """INSERT INTO Appointment (place, meet_time, status, room_id)
             VALUES (%s, %s, %s, %s)
             ON DUPLICATE KEY UPDATE place=VALUES(place), meet_time=VALUES(meet_time), status=VALUES(status)"""
    cursor.execute(sql, (place, meet_time, status, room_id))

    # 약속이 완료되면 판매글 상태도 '판매완료'로 변경
    if status == "완료":
        cursor.execute("""UPDATE Item_Post p JOIN Chat_Room r ON p.post_id = r.post_id
                          SET p.status='판매완료' WHERE r.room_id=%s""", (room_id,))
    elif status == "예정":
        cursor.execute("""UPDATE Item_Post p JOIN Chat_Room r ON p.post_id = r.post_id
                          SET p.status='예약중' WHERE r.room_id=%s""", (room_id,))
    conn.commit()
    cursor.close()
    conn.close()
    return redirect(f"/chat/{room_id}")


# ---------------- 마이페이지 ----------------
@app.route("/mypage")
def mypage():
    if "user_id" not in session:
        return redirect("/login")
    user_id = session["user_id"]

    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    # 파생 속성(나이)을 포함한 view 사용
    cursor.execute("""SELECT ua.*, n.province, n.city, n.district FROM UsersWithAge ua
                      JOIN Neighborhood n ON ua.neighborhood_id = n.neighborhood_id
                      WHERE ua.user_id=%s""", (user_id,))
    user = cursor.fetchone()

    cursor.execute(POST_LIST_SQL + " WHERE p.writer_id=%s" + ORDER_RECENT, (user_id,))
    my_posts = cursor.fetchall()

    cursor.execute(POST_LIST_SQL + " JOIN Likes lk ON lk.post_id = p.post_id"
                   " WHERE lk.user_id=%s ORDER BY lk.likes_at DESC", (user_id,))
    liked_posts = cursor.fetchall()

    cursor.execute(MY_ROOMS_SQL, (user_id,))
    rooms = cursor.fetchall()

    cursor.close()
    conn.close()
    return render_template("mypage.html", user=user, my_posts=my_posts,
                           liked_posts=liked_posts, rooms=rooms)


# ---------------- DB 과제 기능 페이지 (SELECT 검색 / JOIN+GROUP BY / INSERT) ----------------
# 1) SELECT: 사용자 입력(검색어, 카테고리, 판매 상태)을 조건으로 판매글 검색
SEARCH_SQL = """SELECT p.post_id, p.title, p.price, p.status, c.category_name, n.district, u.nickname, p.created_at
FROM Item_Post p
JOIN Category c     ON p.category_id = c.category_id
JOIN Neighborhood n ON p.neighborhood_id = n.neighborhood_id
JOIN Users u        ON p.writer_id = u.user_id
WHERE p.title LIKE %s
  AND (%s = '' OR p.category_id = %s)
  AND (%s = '' OR p.status = %s)
ORDER BY p.created_at DESC"""

# 2) SELECT + JOIN + GROUP BY: 동네별 매물 수 / 거래완료 수 / 평균·최고 가격
GROUP_SQL = """SELECT n.district, COUNT(p.post_id) AS post_cnt,
       SUM(p.status = '판매완료') AS sold_cnt,
       ROUND(AVG(p.price)) AS avg_price, MAX(p.price) AS max_price
FROM Neighborhood n
JOIN Item_Post p ON p.neighborhood_id = n.neighborhood_id
GROUP BY n.neighborhood_id, n.district
HAVING COUNT(p.post_id) >= %s
ORDER BY post_cnt DESC, avg_price DESC"""

# 3) INSERT: 일반 개체(Users)에 새 행 추가
INSERT_SQL = """INSERT INTO Users (user_id, password, nickname, name, birthday, phone, neighborhood_id)
VALUES (%s, %s, %s, %s, %s, %s, %s)"""

# DBMS가 INSERT를 거부했을 때 보여줄 메시지 (MySQL 오류 번호 -> 설명)
DB_ERRORS = {
    1062: "중복 오류: 이미 존재하는 기본키(user_id) 또는 UNIQUE 값(닉네임/전화번호)입니다.",
    1048: "NOT NULL 위반: 필수 항목이 비어 있습니다.",
    1452: "외래키 위반: 존재하지 않는 동네입니다.",
    1406: "길이 초과: 입력값이 컬럼 최대 길이보다 깁니다.",
}


@app.route("/db", methods=["GET", "POST"])
def db_page():
    conn = get_db()
    cursor = conn.cursor(dictionary=True)

    # ---- 3) INSERT ----
    insert_result = None
    form = {}
    if request.method == "POST":
        form = request.form
        # 빈 칸은 NULL로 보내서 NOT NULL 제약을 DBMS가 직접 검사하게 함
        values = [form.get(k, "").strip() or None for k in
                  ("user_id", "password", "nickname", "name", "birthday", "phone", "neighborhood_id")]
        try:
            cursor.execute(INSERT_SQL, values)
            conn.commit()
            cursor.execute("""SELECT u.user_id, u.password, u.nickname, u.name, u.birthday, u.join_date,
                                     u.phone, n.district
                              FROM Users u JOIN Neighborhood n ON u.neighborhood_id = n.neighborhood_id
                              WHERE u.user_id=%s""", (values[0],))
            insert_result = {"ok": True, "row": cursor.fetchone()}
            form = {}
        except mysql.connector.Error as e:
            conn.rollback()
            insert_result = {"ok": False, "errno": e.errno, "dbms_msg": e.msg,
                             "msg": DB_ERRORS.get(e.errno, "데이터베이스 오류로 저장하지 못했습니다.")}

    # ---- 1) 조건 검색 ----
    keyword = request.args.get("keyword", "")
    category_id = request.args.get("category_id", "")
    status = request.args.get("status", "")
    cursor.execute(SEARCH_SQL, (f"%{keyword}%", category_id, category_id, status, status))
    search_rows = cursor.fetchall()

    # ---- 2) JOIN + GROUP BY ----
    min_count = int(request.args.get("min_count", 1))
    cursor.execute(GROUP_SQL, (min_count,))
    group_rows = cursor.fetchall()

    cursor.execute("SELECT * FROM Category ORDER BY category_id")
    categories = cursor.fetchall()
    cursor.execute("SELECT * FROM Neighborhood ORDER BY neighborhood_id")
    neighborhoods = cursor.fetchall()
    cursor.close()
    conn.close()

    return render_template("db.html", search_rows=search_rows, group_rows=group_rows,
                           insert_result=insert_result, form=form,
                           categories=categories, neighborhoods=neighborhoods,
                           keyword=keyword, category_id=category_id, status=status, min_count=min_count,
                           SEARCH_SQL=SEARCH_SQL, GROUP_SQL=GROUP_SQL, INSERT_SQL=INSERT_SQL)


if __name__ == "__main__":
    app.run(debug=True)
