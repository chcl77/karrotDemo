-- 당근마켓 최종 데이터베이스 스키마
-- HW2 스키마(ER_Diagram_Assignment.sql) 대비 변경 사항:
--   * Users 테이블에 password 컬럼 추가 (로그인용, 데모이므로 평문 저장)
-- 그 외 테이블, 제약조건(PK/FK/UNIQUE/CHECK), 뷰는 HW2와 동일
-- 실행 순서: 1) schema.sql  2) seed.sql (샘플 데이터)

CREATE DATABASE IF NOT EXISTS AssignmentDB1;
USE AssignmentDB1;

-- 동네 정보
CREATE TABLE Neighborhood (
    neighborhood_id INT          NOT NULL AUTO_INCREMENT,
    province        VARCHAR(30)  NOT NULL,
    city            VARCHAR(30)  NOT NULL,
    district        VARCHAR(30)  NOT NULL,
    CONSTRAINT PK_Neighborhood PRIMARY KEY (neighborhood_id)
);

-- 카테고리
CREATE TABLE Category (
    category_id   INT          NOT NULL AUTO_INCREMENT,
    category_name VARCHAR(50)  NOT NULL,
    CONSTRAINT PK_Category PRIMARY KEY (category_id),
    CONSTRAINT UQ_Category_name UNIQUE (category_name)
);

-- 사용자
CREATE TABLE Users (
    user_id         VARCHAR(30)  NOT NULL,
    password        VARCHAR(50)  NOT NULL,                  -- [변경] HW2 이후 추가: 로그인 비밀번호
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

-- 판매글
CREATE TABLE Item_Post (
    post_id         INT           NOT NULL AUTO_INCREMENT,
    title           VARCHAR(100)  NOT NULL,
    price           INT           NOT NULL,
    status          VARCHAR(20)   NOT NULL DEFAULT '판매중',
    contents        TEXT,
    created_at      DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    writer_id       VARCHAR(30)   NOT NULL, -- user_id가 매핑되는 곳으로 writer_id로 저장
    neighborhood_id INT           NOT NULL,
    category_id     INT           NOT NULL,
    CONSTRAINT PK_Item_Post PRIMARY KEY (post_id),
    CONSTRAINT FK_Item_Post_Writer
        FOREIGN KEY (writer_id) REFERENCES Users(user_id),
    CONSTRAINT FK_Item_Post_Neighborhood
        FOREIGN KEY (neighborhood_id) REFERENCES Neighborhood(neighborhood_id),
    CONSTRAINT FK_Item_Post_Category
        FOREIGN KEY (category_id) REFERENCES Category(category_id),
    CONSTRAINT CH_Item_Post_price CHECK (price >= 0) -- 가격은 0원 이상으로 음수가 되지 않도록 제한
);

-- 다중값 속성 image_url
CREATE TABLE Item_Image (
    post_id   INT           NOT NULL,
    image_url VARCHAR(500)  NOT NULL,
    CONSTRAINT PK_Item_Image PRIMARY KEY (post_id, image_url),
    CONSTRAINT FK_Item_Image_Post
        FOREIGN KEY (post_id) REFERENCES Item_Post(post_id) ON DELETE CASCADE
);

-- Likes (판매글에 좋아요를 표시한 유저 정보) (M:N)
CREATE TABLE Likes (
    user_id   VARCHAR(30)  NOT NULL,
    post_id   INT       NOT NULL,
    likes_at  DATETIME  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT PK_Likes PRIMARY KEY (user_id, post_id),
    CONSTRAINT FK_Likes_Users
        FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE,
    CONSTRAINT FK_Likes_Item_Post
        FOREIGN KEY (post_id) REFERENCES Item_Post(post_id) ON DELETE CASCADE
);

-- 채팅방
CREATE TABLE Chat_Room (
    room_id    INT           NOT NULL AUTO_INCREMENT,
    title      VARCHAR(100),
    created_at DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    post_id    INT           NOT NULL,
    CONSTRAINT PK_Chat_Room PRIMARY KEY (room_id),
    CONSTRAINT FK_Chat_Room_Item_Post
        FOREIGN KEY (post_id) REFERENCES Item_Post(post_id)
);

-- Participate_In (채팅방 참여 유저 정보) (M:N)
CREATE TABLE Participate_In (
    user_id VARCHAR(30)  NOT NULL,
    room_id INT          NOT NULL,
    roles   VARCHAR(20)  NOT NULL,
    CONSTRAINT PK_Participate_In PRIMARY KEY (user_id, room_id),
    CONSTRAINT FK_Participate_In_Users
        FOREIGN KEY (user_id) REFERENCES Users(user_id) ON DELETE CASCADE,
    CONSTRAINT FK_Participate_In_Chat_Room
        FOREIGN KEY (room_id) REFERENCES Chat_Room(room_id) ON DELETE CASCADE,
    CONSTRAINT CH_Participate_In_roles CHECK (roles IN ('buyer', 'seller')) -- 채팅방 참여자는 구매자, 판매자로 역할을 할당받아 참여
);

-- Chat_Message (Weak Entity)
CREATE TABLE Chat_Message (
    room_id   INT       NOT NULL,
    msg_no    INT       NOT NULL,
    contents  TEXT      NOT NULL,
    sent_at   DATETIME  NOT NULL DEFAULT CURRENT_TIMESTAMP,
    sender_id VARCHAR(30)  NOT NULL, -- user_id가 매핑되는 곳으로 sender_id로 저장
    CONSTRAINT PK_Chat_Message PRIMARY KEY (room_id, msg_no),
    CONSTRAINT FK_Chat_Message_Chat_Room
        FOREIGN KEY (room_id) REFERENCES Chat_Room(room_id) ON DELETE CASCADE,
    CONSTRAINT FK_Chat_Message_Sender
        FOREIGN KEY (sender_id) REFERENCES Users(user_id)
);

-- 최종 거래 약속
CREATE TABLE Appointment (
    appt_id    INT           NOT NULL AUTO_INCREMENT,
    created_at DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
    place      VARCHAR(100)  NOT NULL,
    meet_time  DATETIME      NOT NULL,
    status     VARCHAR(20)   NOT NULL DEFAULT '예정',
    room_id    INT           NOT NULL,
    CONSTRAINT PK_Appointment PRIMARY KEY (appt_id),
    CONSTRAINT UQ_Appointment_room UNIQUE (room_id),
    CONSTRAINT FK_Appointment_Chat_Room
        FOREIGN KEY (room_id) REFERENCES Chat_Room(room_id) ON DELETE CASCADE
);

-- 파생 속성인 나이를 포함하는 view
CREATE VIEW UsersWithAge AS
SELECT *, (YEAR(CURDATE()) - YEAR(u.birthday) + 1) AS age
FROM Users u;
