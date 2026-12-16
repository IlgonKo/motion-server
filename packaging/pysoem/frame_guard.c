            /* A cancelled mailbox frame can arrive after its slot was reused
             * by a PDO. Check physical-address replies before routing by index. */
            if (idxf < EC_MAXBUF)
            {
               const ec_comt *tx = (const ec_comt *)&(*stack->txbuf)[idxf][ETH_HEADERSIZE];
               if ((ecp->command == EC_CMD_FPRD || ecp->command == EC_CMD_FPWR ||
                    tx->command == EC_CMD_FPRD || tx->command == EC_CMD_FPWR) &&
                   (tx->command != ecp->command || tx->ADP != ecp->ADP ||
                    tx->ADO != ecp->ADO || tx->dlength != ecp->dlength ||
                    tx->elength != ecp->elength))
                  idxf = EC_MAXBUF;
            }
