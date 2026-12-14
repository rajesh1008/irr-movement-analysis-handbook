-- Opening case seed (synthetic). Raw values in thousands of XTS (ISO 4217 code reserved for testing).
INSERT INTO basis VALUES ('BASIS-CBS-12M','12-month earnings, constant balance sheet',12,'constant','2026-01-01',NULL);
INSERT INTO entity VALUES ('ENT-DRB','Domestic Retail Bank (synthetic)','domestic_retail_bank',NULL),
 ('ENT-CBG','Cross-Border Group (synthetic)','cross_border_group',NULL),
 ('ENT-MBS','Mutual / Building Society (synthetic)','mutual_building_society',NULL);
INSERT INTO scenario VALUES ('SCN-PAR-UP-200','Parallel +200bp, instantaneous','parallel',200,'2026-01-01',NULL);
INSERT INTO metric VALUES
 ('EARN_SENS_12M','Earnings sensitivity: shock minus base net interest income over 12 months (institutional labels: IRE, NII sensitivity, EaR)','XTS thousands','12 months','Earnings risk owner, ALM desk','shock minus base; positive = earnings rise'),
 ('EV_SENS','Economic-value sensitivity: shock minus base present value (institutional labels: EVS, delta EVE)','XTS thousands','full remaining life','Value risk owner, balance-sheet valuation','shock minus base; positive = value rises');
INSERT INTO driver VALUES ('POSITION','Position changes: maturities, new business, prepayments, transfers','Balance sheet analyst',0),
 ('CURVE','Market curve move (closing market data cut)','Market data owner',0),
 ('UNEXPLAINED','Residual: closing - opening - explained','Earnings risk analyst, ALM desk',1);
INSERT INTO run VALUES
('RUN-20261208-OFF','official','2026-12-08','2026-12-08T21:05:00','BASIS-CBS-12M','eng-7.2.0','AS-1208','final',NULL,'positions 2026-12-08; curve 2026-12-08 17:30; assumptions AS-1208'),
('CF-20261209-01','counterfactual','2026-12-09','2026-12-09T19:10:00','BASIS-CBS-12M','eng-7.2.0','AS-1208','final',NULL,'opening curve, assumptions and method; closing positions (maturities, new business, prepayments)'),
('CF-20261209-02','counterfactual','2026-12-09','2026-12-09T19:40:00','BASIS-CBS-12M','eng-7.2.0','AS-1208','final',NULL,'closing positions; closing curve (market data cut 2026-12-09 17:30); opening assumptions and method'),
('RUN-20261209-OFF','official','2026-12-09','2026-12-09T20:15:00','BASIS-CBS-12M','eng-7.2.0','AS-1208','superseded',NULL,'positions 2026-12-09; curve 2026-12-09 17:30; assumptions AS-1208'),
('RUN-20261209-OFF-R2','official','2026-12-09','2026-12-10T10:20:00','BASIS-CBS-12M','eng-7.2.1','AS-1209','final','RUN-20261209-OFF','reissue: engine patch eng-7.2.1; assumptions AS-1209 per parameter-change notice PCN-0457');
INSERT INTO run_result VALUES
('RUN-20261208-OFF','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',12000),
('CF-20261209-01','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',7000),
('CF-20261209-02','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',9000),
('RUN-20261209-OFF','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',9000),
('RUN-20261209-OFF-R2','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',8600);
INSERT INTO walk VALUES
('W-20261209-DRB-CLOSED','RUN-20261208-OFF','RUN-20261209-OFF','BASIS-CBS-12M','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',50,'Earnings risk analyst, ALM desk','2026-12-09T20:30:00','2026-12-09T20:15:00'),
('W-20261209-DRB-OPEN','RUN-20261208-OFF','RUN-20261209-OFF-R2','BASIS-CBS-12M','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',50,'Earnings risk analyst, ALM desk','2026-12-10T10:35:00','2026-12-10T10:20:00');
INSERT INTO walk_step VALUES
('W-20261209-DRB-CLOSED',1,'POSITION',-5000,'mn_1dp','explained','CF-20261209-01','opening curve, assumptions and method; closing positions (maturities, new business, prepayments)'),
('W-20261209-DRB-CLOSED',2,'CURVE',2000,'mn_1dp','explained','CF-20261209-02','closing positions; closing curve (market data cut 2026-12-09 17:30); opening assumptions and method'),
('W-20261209-DRB-CLOSED',3,'UNEXPLAINED',0,'mn_1dp','within_tolerance',NULL,'closing - opening - explained'),
('W-20261209-DRB-OPEN',1,'POSITION',-5000,'mn_1dp','explained','CF-20261209-01','opening curve, assumptions and method; closing positions (maturities, new business, prepayments)'),
('W-20261209-DRB-OPEN',2,'CURVE',2000,'mn_1dp','explained','CF-20261209-02','closing positions; closing curve (market data cut 2026-12-09 17:30); opening assumptions and method'),
('W-20261209-DRB-OPEN',3,'UNEXPLAINED',-400,'mn_1dp','open',NULL,'closing - opening - explained');
