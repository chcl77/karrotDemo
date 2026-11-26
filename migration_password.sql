-- 비밀번호 로그인을 위한 Users 테이블 변경 (스키마 생성 후, seed.sql 실행 전에 한 번만 실행)
-- 데모용이므로 비밀번호는 해시 없이 그대로 저장
USE AssignmentDB1;

ALTER TABLE Users ADD COLUMN password VARCHAR(50) NULL AFTER user_id;

-- 이미 있는 사용자는 임시 비밀번호 '1234'
UPDATE Users SET password = '1234' WHERE password IS NULL;

ALTER TABLE Users MODIFY password VARCHAR(50) NOT NULL;
