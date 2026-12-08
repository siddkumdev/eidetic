CREATE CONSTRAINT `constraint_unique_Decision_id` FOR (n:`Decision`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `constraint_unique_Permission_id` FOR (n:`Permission`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `constraint_unique_Person_id` FOR (n:`Person`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `constraint_unique_Request_id` FOR (n:`Request`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `constraint_unique_Risk_id` FOR (n:`Risk`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `constraint_unique_Role_id` FOR (n:`Role`) REQUIRE (n.`id`) IS UNIQUE;
CREATE CONSTRAINT `constraint_unique_Team_id` FOR (n:`Team`) REQUIRE (n.`id`) IS UNIQUE;
