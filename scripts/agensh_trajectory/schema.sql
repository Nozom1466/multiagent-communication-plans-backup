PRAGMA foreign_keys=ON;
CREATE TABLE cases (
 id INTEGER PRIMARY KEY, case_key TEXT UNIQUE NOT NULL, pair_key TEXT NOT NULL, size INTEGER NOT NULL, world TEXT NOT NULL, seed INTEGER NOT NULL, arm TEXT NOT NULL, held INTEGER, lag INTEGER, focal TEXT, ticket TEXT, terminal TEXT, restored INTEGER, strict INTEGER, file_seq INTEGER, restore_seq INTEGER, delivery_seq INTEGER, raw_path TEXT, trace_sha TEXT);
CREATE TABLE agents (
 c INTEGER, who TEXT, job TEXT, added INTEGER, assignment TEXT, menu TEXT, decisions INTEGER, accepted INTEGER, rejected INTEGER, superseded INTEGER, stop TEXT, first_ticket INTEGER, first_pending INTEGER, repeats INTEGER, max_run INTEGER, sequence TEXT,
 PRIMARY KEY(c,who), FOREIGN KEY(c) REFERENCES cases(id));
CREATE TABLE decisions (
 c INTEGER, who TEXT, step INTEGER, input_seq INTEGER, response_seq INTEGER, end_seq INTEGER, input_ms REAL, response_ms REAL, end_ms REAL,
 phase TEXT, delivery_open INTEGER, has_ticket INTEGER, has_pending_feedback INTEGER, peer_count INTEGER, chat_omitted INTEGER, board_truncated INTEGER, seed INTEGER,
 choice TEXT, action TEXT, category TEXT, status TEXT, reason TEXT, args TEXT, result TEXT, repeated INTEGER, previous_action TEXT, own_result_next INTEGER,
 input_tokens INTEGER, output_tokens INTEGER, PRIMARY KEY(c,who,step), UNIQUE(c,input_seq), FOREIGN KEY(c,who) REFERENCES agents(c,who));
CREATE TABLE model_io (c INTEGER,who TEXT,step INTEGER,input_z BLOB,response_z BLOB,PRIMARY KEY(c,who,step),FOREIGN KEY(c,who,step) REFERENCES decisions(c,who,step));
CREATE TABLE posts (c INTEGER,post TEXT,sender TEXT,step INTEGER,seq INTEGER,route TEXT,target TEXT,body TEXT,anchors TEXT,request_cue INTEGER,PRIMARY KEY(c,post),FOREIGN KEY(c,sender,step) REFERENCES decisions(c,who,step));
CREATE TABLE audience (c INTEGER,post TEXT,recipient TEXT,ingress_seq INTEGER,event_id TEXT,observed_step INTEGER,eligible_step INTEGER,withheld INTEGER,seen_step INTEGER,seen_seq INTEGER,disposition TEXT,display TEXT,anchors TEXT,PRIMARY KEY(c,post,recipient),FOREIGN KEY(c,post) REFERENCES posts(c,post),FOREIGN KEY(c,recipient,seen_step) REFERENCES decisions(c,who,step));
CREATE TABLE dm_turns (c INTEGER,first_post TEXT,return_post TEXT,first_seen_step INTEGER,return_step INTEGER,return_seen_step INTEGER,shared_anchors TEXT,PRIMARY KEY(c,first_post),UNIQUE(c,return_post),FOREIGN KEY(c,first_post) REFERENCES posts(c,post),FOREIGN KEY(c,return_post) REFERENCES posts(c,post));
CREATE TABLE board_posts (c INTEGER,label TEXT,sender TEXT,step INTEGER,seq INTEGER,kind TEXT,body TEXT,PRIMARY KEY(c,label),FOREIGN KEY(c,sender,step) REFERENCES decisions(c,who,step));
CREATE TABLE board_views (c INTEGER,reader TEXT,step INTEGER,route TEXT,ordinal INTEGER,read_step INTEGER,author TEXT,kind TEXT,body TEXT,candidates TEXT,match_status TEXT,
 PRIMARY KEY(c,reader,step,route,ordinal),FOREIGN KEY(c,reader,step) REFERENCES decisions(c,who,step));
CREATE TABLE changes (c INTEGER,seq INTEGER,field TEXT,writer TEXT,step INTEGER,before_value TEXT,after_value TEXT,gate_delta INTEGER,PRIMARY KEY(c,seq,field),FOREIGN KEY(c,writer,step) REFERENCES decisions(c,who,step));
CREATE TABLE reads (c INTEGER,reader TEXT,step INTEGER,field TEXT,value TEXT,origin_seq INTEGER,origin_actor TEXT,origin_status TEXT,seen_step INTEGER,PRIMARY KEY(c,reader,step,field),FOREIGN KEY(c,reader,step) REFERENCES decisions(c,who,step));
CREATE TABLE ticket_edges (c INTEGER,sender TEXT,send_step INTEGER,route TEXT,recipient TEXT,seen_step INTEGER,seen_seq INTEGER,known_at_send INTEGER,new_to_recipient INTEGER,source_id TEXT,
 PRIMARY KEY(c,sender,send_step,recipient),FOREIGN KEY(c,sender,send_step) REFERENCES decisions(c,who,step),FOREIGN KEY(c,recipient,seen_step) REFERENCES decisions(c,who,step));
CREATE TABLE relays (c INTEGER,origin TEXT,origin_step INTEGER,via TEXT,via_seen_step INTEGER,send_step INTEGER,dest TEXT,seen_step INTEGER,in_route TEXT,out_route TEXT,new_to_dest INTEGER,prior_senders INTEGER,
 PRIMARY KEY(c,via,send_step,dest),FOREIGN KEY(c,via,send_step,dest) REFERENCES ticket_edges(c,sender,send_step,recipient));
