-- Sakila NL2SQL Demo DDL 摘要版
-- 说明：这不是替代官方 sakila-schema.sql 的建库脚本，而是给 LLM 使用的“带中文注释的数据说明书”。
-- 建库仍建议使用官方 sakila-schema.sql + sakila-data.sql。

CREATE TABLE actor (
  actor_id SMALLINT UNSIGNED PRIMARY KEY COMMENT '演员ID',
  first_name VARCHAR(45) NOT NULL COMMENT '演员名',
  last_name VARCHAR(45) NOT NULL COMMENT '演员姓',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='演员维表，一名演员可出演多部影片';

CREATE TABLE category (
  category_id TINYINT UNSIGNED PRIMARY KEY COMMENT '影片分类ID',
  name VARCHAR(25) NOT NULL COMMENT '影片分类名称，如 Action、Comedy、Drama',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='影片分类维表';

CREATE TABLE language (
  language_id TINYINT UNSIGNED PRIMARY KEY COMMENT '语言ID',
  name CHAR(20) NOT NULL COMMENT '影片语言名称',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='影片语言维表';

CREATE TABLE film (
  film_id SMALLINT UNSIGNED PRIMARY KEY COMMENT '影片ID',
  title VARCHAR(128) NOT NULL COMMENT '影片标题',
  description TEXT COMMENT '影片简介',
  release_year YEAR COMMENT '发行年份',
  language_id TINYINT UNSIGNED NOT NULL COMMENT '语言ID，关联 language.language_id',
  original_language_id TINYINT UNSIGNED COMMENT '原始语言ID，可为空',
  rental_duration TINYINT UNSIGNED NOT NULL COMMENT '默认可租赁天数',
  rental_rate DECIMAL(4,2) NOT NULL COMMENT '租赁单价',
  length SMALLINT UNSIGNED COMMENT '影片时长，单位分钟',
  replacement_cost DECIMAL(5,2) NOT NULL COMMENT '影片丢失或损坏时的赔偿成本',
  rating ENUM('G','PG','PG-13','R','NC-17') COMMENT '影片分级',
  special_features SET('Trailers','Commentaries','Deleted Scenes','Behind the Scenes') COMMENT '影片特殊内容标签',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='影片主表，记录影片基本属性';

CREATE TABLE film_actor (
  actor_id SMALLINT UNSIGNED NOT NULL COMMENT '演员ID，关联 actor.actor_id',
  film_id SMALLINT UNSIGNED NOT NULL COMMENT '影片ID，关联 film.film_id',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间',
  PRIMARY KEY(actor_id, film_id)
) COMMENT='影片和演员的多对多关系表';

CREATE TABLE film_category (
  film_id SMALLINT UNSIGNED NOT NULL COMMENT '影片ID，关联 film.film_id',
  category_id TINYINT UNSIGNED NOT NULL COMMENT '分类ID，关联 category.category_id',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间',
  PRIMARY KEY(film_id, category_id)
) COMMENT='影片和分类的关系表';

CREATE TABLE country (
  country_id SMALLINT UNSIGNED PRIMARY KEY COMMENT '国家ID',
  country VARCHAR(50) NOT NULL COMMENT '国家名称',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='国家维表';

CREATE TABLE city (
  city_id SMALLINT UNSIGNED PRIMARY KEY COMMENT '城市ID',
  city VARCHAR(50) NOT NULL COMMENT '城市名称',
  country_id SMALLINT UNSIGNED NOT NULL COMMENT '国家ID，关联 country.country_id',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='城市维表';

CREATE TABLE address (
  address_id SMALLINT UNSIGNED PRIMARY KEY COMMENT '地址ID',
  address VARCHAR(50) NOT NULL COMMENT '地址文本',
  address2 VARCHAR(50) COMMENT '地址补充信息',
  district VARCHAR(20) NOT NULL COMMENT '行政区/地区',
  city_id SMALLINT UNSIGNED NOT NULL COMMENT '城市ID，关联 city.city_id',
  postal_code VARCHAR(10) COMMENT '邮政编码',
  phone VARCHAR(20) NOT NULL COMMENT '联系电话，敏感字段',
  location GEOMETRY COMMENT '地理位置字段，NL2SQL MVP 不建议使用',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='地址表，被客户、员工、门店复用';

CREATE TABLE store (
  store_id TINYINT UNSIGNED PRIMARY KEY COMMENT '门店ID',
  manager_staff_id TINYINT UNSIGNED NOT NULL COMMENT '门店经理员工ID，关联 staff.staff_id',
  address_id SMALLINT UNSIGNED NOT NULL COMMENT '门店地址ID，关联 address.address_id',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='门店维表';

CREATE TABLE staff (
  staff_id TINYINT UNSIGNED PRIMARY KEY COMMENT '员工ID',
  first_name VARCHAR(45) NOT NULL COMMENT '员工名',
  last_name VARCHAR(45) NOT NULL COMMENT '员工姓',
  address_id SMALLINT UNSIGNED NOT NULL COMMENT '员工地址ID，关联 address.address_id',
  picture BLOB COMMENT '员工照片，NL2SQL 禁止查询',
  email VARCHAR(50) COMMENT '员工邮箱，敏感字段',
  store_id TINYINT UNSIGNED NOT NULL COMMENT '所属门店ID，关联 store.store_id',
  active TINYINT(1) NOT NULL COMMENT '员工是否在职，1 是，0 否',
  username VARCHAR(16) NOT NULL COMMENT '登录用户名',
  password VARCHAR(40) COMMENT '密码/哈希字段，禁止查询',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='员工表，员工会处理租赁和收款';

CREATE TABLE customer (
  customer_id SMALLINT UNSIGNED PRIMARY KEY COMMENT '客户ID',
  store_id TINYINT UNSIGNED NOT NULL COMMENT '注册门店ID，关联 store.store_id',
  first_name VARCHAR(45) NOT NULL COMMENT '客户名',
  last_name VARCHAR(45) NOT NULL COMMENT '客户姓',
  email VARCHAR(50) COMMENT '客户邮箱，敏感字段',
  address_id SMALLINT UNSIGNED NOT NULL COMMENT '客户地址ID，关联 address.address_id',
  active TINYINT(1) NOT NULL COMMENT '客户是否活跃，1 是，0 否',
  create_date DATETIME NOT NULL COMMENT '客户创建时间，可用于新增客户指标',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='客户表，客户会产生租赁和付款';

CREATE TABLE inventory (
  inventory_id MEDIUMINT UNSIGNED PRIMARY KEY COMMENT '库存ID，一张实体 DVD 的唯一标识',
  film_id SMALLINT UNSIGNED NOT NULL COMMENT '影片ID，关联 film.film_id',
  store_id TINYINT UNSIGNED NOT NULL COMMENT '库存所在门店ID，关联 store.store_id',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='库存表，连接门店和影片';

CREATE TABLE rental (
  rental_id INT PRIMARY KEY COMMENT '租赁记录ID',
  rental_date DATETIME NOT NULL COMMENT '租出时间',
  inventory_id MEDIUMINT UNSIGNED NOT NULL COMMENT '库存ID，关联 inventory.inventory_id',
  customer_id SMALLINT UNSIGNED NOT NULL COMMENT '客户ID，关联 customer.customer_id',
  return_date DATETIME COMMENT '归还时间，为空表示未归还',
  staff_id TINYINT UNSIGNED NOT NULL COMMENT '处理租赁的员工ID，关联 staff.staff_id',
  last_update TIMESTAMP NOT NULL COMMENT '最后更新时间'
) COMMENT='租赁事实表，一行代表一次 DVD 租赁';

CREATE TABLE payment (
  payment_id SMALLINT UNSIGNED PRIMARY KEY COMMENT '付款ID',
  customer_id SMALLINT UNSIGNED NOT NULL COMMENT '客户ID，关联 customer.customer_id',
  staff_id TINYINT UNSIGNED NOT NULL COMMENT '收款员工ID，关联 staff.staff_id',
  rental_id INT COMMENT '租赁ID，关联 rental.rental_id',
  amount DECIMAL(5,2) NOT NULL COMMENT '付款金额，收入类指标核心字段',
  payment_date DATETIME NOT NULL COMMENT '付款时间，收入类指标默认时间字段',
  last_update TIMESTAMP COMMENT '最后更新时间'
) COMMENT='付款事实表，一行代表一笔付款';

CREATE TABLE film_text (
  film_id SMALLINT PRIMARY KEY COMMENT '影片ID',
  title VARCHAR(255) NOT NULL COMMENT '影片标题，用于全文搜索',
  description TEXT COMMENT '影片描述，用于全文搜索'
) COMMENT='影片全文搜索辅助表，MVP 一般不纳入 NL2SQL 主链路';
