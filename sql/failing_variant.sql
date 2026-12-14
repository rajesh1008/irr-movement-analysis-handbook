-- Failing variants: the reconciliation query must flag both.
-- (a) residual row omitted: the walk silently claims +8.6 is explained by -5 and +2.
INSERT INTO walk VALUES ('W-FAIL-NO-RESIDUAL','RUN-20261208-OFF','RUN-20261209-OFF-R2','BASIS-CBS-12M','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',50,'Earnings risk analyst, ALM desk','2026-12-10T10:35:00','2026-12-10T10:20:00');
INSERT INTO walk_step VALUES
('W-FAIL-NO-RESIDUAL',1,'POSITION',-5000,'mn_1dp','explained','CF-20261209-01',NULL),
('W-FAIL-NO-RESIDUAL',2,'CURVE',2000,'mn_1dp','explained','CF-20261209-02',NULL);
-- (b) residual typed by hand as -0.3 instead of computed: the bridge no longer foots.
INSERT INTO walk VALUES ('W-FAIL-NOT-FOOT','RUN-20261208-OFF','RUN-20261209-OFF-R2','BASIS-CBS-12M','ENT-DRB','XTS','SCN-PAR-UP-200','EARN_SENS_12M',50,'Earnings risk analyst, ALM desk','2026-12-10T10:35:00','2026-12-10T10:20:00');
INSERT INTO walk_step VALUES
('W-FAIL-NOT-FOOT',1,'POSITION',-5000,'mn_1dp','explained','CF-20261209-01',NULL),
('W-FAIL-NOT-FOOT',2,'CURVE',2000,'mn_1dp','explained','CF-20261209-02',NULL),
('W-FAIL-NOT-FOOT',3,'UNEXPLAINED',-300,'mn_1dp','open',NULL,'typed by hand');
