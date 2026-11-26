# 당근마켓 — 동네 중고거래 웹 DB 구현 보고서

- 구현: Flask + MySQL (`mysql.connector`)
- 데이터베이스: `AssignmentDB1`
- 기능 페이지: `/db` (상단 메뉴 **DB 기능**)

---

## 1. 도메인과 최종 스키마

### 1.1 도메인

충청북도 **청주시 동네 기반 중고거래 서비스(당근마켓)**.
사용자는 자기 동네를 인증해 가입하고, 판매글을 올리고(사진 여러 장), 다른 사람의 글에 관심(좋아요)을 누르고,
구매자·판매자로 채팅방에 참여해 메시지를 주고받은 뒤 최종 거래 약속을 잡는다.

![메인 화면](img/00_home.png)

*그림 1. 구현한 웹 페이지 메인 화면 (판매글 카드, 동네·카테고리 필터)*

### 1.2 최종 스키마

**굵게** = 기본키(PK), *기울임* = 외래키(FK)

| 테이블 | 컬럼 | 비고 |
|---|---|---|
| Neighborhood | **neighborhood_id**, province, city, district | 동네 (청주시 10개 동) |
| Category | **category_id**, category_name | category_name UNIQUE |
| Users | **user_id**, `password`, nickname, name, birthday, join_date, phone, *neighborhood_id* | nickname·phone UNIQUE, FK → Neighborhood<br>**`password` 추가 (HW2 이후 변경)** |
| Item_Post | **post_id**, title, price, status, contents, created_at, *writer_id*, *neighborhood_id*, *category_id* | FK → Users, Neighborhood, Category<br>CHECK (price >= 0) |
| Item_Image | ***post_id***, **image_url** | 다중값 속성, FK → Item_Post (ON DELETE CASCADE) |
| Likes | ***user_id***, ***post_id***, likes_at | M:N 관계 (Users – Item_Post) |
| Chat_Room | **room_id**, title, created_at, *post_id* | FK → Item_Post |
| Participate_In | ***user_id***, ***room_id***, roles | M:N 관계, CHECK (roles IN ('buyer','seller')) |
| Chat_Message | ***room_id***, **msg_no**, contents, sent_at, *sender_id* | 약한 개체 (Chat_Room에 종속) |
| Appointment | **appt_id**, created_at, place, meet_time, status, *room_id* | room_id UNIQUE (채팅방당 약속 1개) |
| UsersWithAge (VIEW) | Users 컬럼 + age | 파생 속성: 나이 = 올해 − 출생연도 + 1 |

전체 DDL은 `schema.sql`에 있다.

### 1.3 HW2 이후 변경 사항

- **Users 테이블에 `password` 컬럼 추가** — 웹 페이지에서 아이디·비밀번호로 로그인하기 위해 추가했다. 데모용이므로 해시 없이 그대로 저장한다.
- 그 외 테이블, 기본키·외래키·UNIQUE·CHECK 제약, 뷰는 HW2와 동일하다.

```sql
-- 최종 Users 테이블
CREATE TABLE Users (
    user_id         VARCHAR(30)  NOT NULL,
    password        VARCHAR(50)  NOT NULL,   -- [변경] HW2 이후 추가
    nickname        VARCHAR(30)  NOT NULL,
    name            VARCHAR(30)  NOT NULL,
    birthday        DATE         NOT NULL,
    join_date       DATE         NOT NULL DEFAULT (CURRENT_DATE),
    phone           VARCHAR(20)  NOT NULL,
    neighborhood_id INT          NOT NULL,
    CONSTRAINT PK_Users PRIMARY KEY (user_id),
    CONSTRAINT UQ_Users_nickname UNIQUE (nickname),
    CONSTRAINT UQ_Users_phone UNIQUE (phone),
    CONSTRAINT FK_Users_Neighborhood
        FOREIGN KEY (neighborhood_id) REFERENCES Neighborhood(neighborhood_id)
);

-- HW2 스키마로 이미 만든 DB에 적용한 변경
ALTER TABLE Users ADD COLUMN password VARCHAR(50) NULL AFTER user_id;
UPDATE Users SET password = '1234' WHERE password IS NULL;   -- 기존 행 기본값
ALTER TABLE Users MODIFY password VARCHAR(50) NOT NULL;
```

### 1.4 샘플 데이터 (모든 테이블 5행 이상)

| 테이블 | 행 수 | 내용 예시 |
|---|:---:|---|
| Neighborhood | 10 | 충청북도 청주시 흥덕구 복대동, 서원구 사창동, 청원구 율량동 … |
| Category | 8 | 디지털기기, 가구/인테리어, 생활가전, 의류, 도서, 스포츠/레저, 유아동, 기타 |
| Users | 9 | carrot01(당근러, 복대동), minjun01(가경동민준) … + INSERT 시연으로 추가한 sujin05 |
| Item_Post | 14 | 아이패드 9세대 280,000원(예약중), 원목 책상 45,000원(판매완료), 소파 나눔 0원 … |
| Item_Image | 16 | 각 판매글의 실제 제품 사진 URL (판매글 1개에 1~2장) |
| Likes | 16 | (apple02, 1), (minjun01, 1), (yuna93, 3) … |
| Chat_Room | 7 | 판매글별 채팅방 |
| Participate_In | 14 | 채팅방마다 buyer 1명 + seller 1명 |
| Chat_Message | 20 | "아이패드 아직 판매하시나요?", "27만원까지 해드릴게요." … |
| Appointment | 6 | 복대동 지웰시티 정문 11/28 19:00(예정), 현대백화점 앞(완료), 취소 1건 … |

샘플 데이터 전체는 `seed.sql`에 있다.

---

## 2. SELECT / INSERT 기능

모든 기능은 웹 페이지 `/db`에 있다. 사용자 입력은 `%s` 자리표시자로 바인딩해 `cursor.execute(sql, params)`로 실행한다.
SELECT 결과는 컬럼 헤더가 있는 표로 보여주고, 결과가 없으면 **"No results"** 를 표시한다.

### 2.1 SELECT — 사용자 입력 조건 검색

> 제목 검색어(텍스트 박스)와 카테고리·판매 상태(드롭다운)를 WHERE 조건으로 사용해 판매글을 검색한다.

```sql
SELECT p.post_id, p.title, p.price, p.status, c.category_name, n.district, u.nickname, p.created_at
FROM Item_Post p
JOIN Category c     ON p.category_id = c.category_id
JOIN Neighborhood n ON p.neighborhood_id = n.neighborhood_id
JOIN Users u        ON p.writer_id = u.user_id
WHERE p.title LIKE %s                      -- '%아이%'
  AND (%s = '' OR p.category_id = %s)      -- 드롭다운 '전체'면 조건 무시
  AND (%s = '' OR p.status = %s)
ORDER BY p.created_at DESC
```

![조건 검색 결과](img/01_search.png)

*그림 2. 검색어 "아이" + 카테고리 "디지털기기" → 2건 (아이폰 13 프로, 아이패드 9세대)*

![조건 검색 결과 없음](img/02_search_empty.png)

*그림 3. 일치하는 행이 없을 때 (검색어 "냉장고") → "No results" 표시*

### 2.2 SELECT — JOIN + GROUP BY

> Neighborhood와 Item_Post를 JOIN하고 동네별로 GROUP BY 하여 매물 수·거래완료 수·평균/최고 가격을 집계한다. (HAVING의 최소 매물 수는 드롭다운 입력)

```sql
SELECT n.district, COUNT(p.post_id) AS post_cnt,
       SUM(p.status = '판매완료') AS sold_cnt,
       ROUND(AVG(p.price)) AS avg_price, MAX(p.price) AS max_price
FROM Neighborhood n
JOIN Item_Post p ON p.neighborhood_id = n.neighborhood_id
GROUP BY n.neighborhood_id, n.district
HAVING COUNT(p.post_id) >= %s
ORDER BY post_cnt DESC, avg_price DESC
```

![동네별 판매 현황](img/03_groupby.png)

*그림 4. 동네별 판매 현황 (최소 매물 수 1개 이상) → 7개 동네*

### 2.3 INSERT — 일반 개체(Users)에 새 행 추가

> 입력 폼의 값으로 Users에 새 회원을 INSERT하고, 성공하면 성공 메시지와 방금 추가된 행을 다시 SELECT해 표로 보여준다.

```sql
INSERT INTO Users (user_id, password, nickname, name, birthday, phone, neighborhood_id)
VALUES (%s, %s, %s, %s, %s, %s, %s);

-- 성공 후 추가된 행 확인
SELECT u.user_id, u.password, u.nickname, u.name, u.birthday, u.join_date, u.phone, n.district
FROM Users u JOIN Neighborhood n ON u.neighborhood_id = n.neighborhood_id
WHERE u.user_id = %s;
```

![INSERT 성공](img/04_insert_ok.png)

*그림 5. INSERT 성공 — sujin05 (오창수진, 오창읍) 추가. join_date는 DEFAULT(CURRENT_DATE)로 자동 입력*

---

## 3. 거부된 INSERT와 오류 메시지

폼의 빈 칸은 빈 문자열이 아니라 `NULL`로 보내서, 제약 검사를 애플리케이션이 아닌 **DBMS가 직접** 하도록 했다.
DBMS가 INSERT를 거부하면 `mysql.connector.Error`를 잡아 `rollback()` 후 오류 번호에 맞는 안내 문구와 MySQL 원본 메시지를 함께 보여준다.
페이지는 정상적으로 다시 표시되며 서버가 멈추지 않는다.

```python
try:
    cursor.execute(INSERT_SQL, values)
    conn.commit()
except mysql.connector.Error as e:          # 1062 중복 키, 1048 NOT NULL 위반, 1452 FK 위반 ...
    conn.rollback()
    insert_result = {"ok": False, "errno": e.errno, "dbms_msg": e.msg,
                     "msg": DB_ERRORS.get(e.errno, "데이터베이스 오류로 저장하지 못했습니다.")}
```

| MySQL 오류 번호 | 화면에 표시하는 안내 문구 |
|:---:|---|
| 1062 | 중복 오류: 이미 존재하는 기본키(user_id) 또는 UNIQUE 값(닉네임/전화번호)입니다. |
| 1048 | NOT NULL 위반: 필수 항목이 비어 있습니다. |
| 1452 | 외래키 위반: 존재하지 않는 동네입니다. |
| 1406 | 길이 초과: 입력값이 컬럼 최대 길이보다 깁니다. |

### 3.1 기본키 중복 (MySQL Error 1062)

> 이미 존재하는 user_id `carrot01`로 INSERT → PRIMARY KEY 중복으로 거부.

![기본키 중복으로 거부](img/05_insert_dup_pk.png)

*그림 6. "중복 오류: 이미 존재하는 기본키(user_id) …" + `Duplicate entry 'carrot01' for key 'users.PRIMARY'`*

### 3.2 NOT NULL 위반 (MySQL Error 1048)

> 이름(name)과 생년월일(birthday)을 비워 INSERT → NOT NULL 컬럼에 NULL이 들어가 거부.

![NOT NULL 위반으로 거부](img/06_insert_not_null.png)

*그림 7. "NOT NULL 위반: 필수 항목이 비어 있습니다." + `Column 'name' cannot be null`*
