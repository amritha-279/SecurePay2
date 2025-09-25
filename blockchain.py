import hashlib
import json
import time
from datetime import datetime

class Block:
    def __init__(self, index, timestamp, data, previous_hash):
        self.index = index
        self.timestamp = timestamp
        self.data = data
        self.previous_hash = previous_hash
        self.hash = self.calculate_hash()
    
    def calculate_hash(self):
        """Calculate SHA-256 hash of the block"""
        block_string = json.dumps({
            "index": self.index,
            "timestamp": self.timestamp,
            "data": self.data,
            "previous_hash": self.previous_hash
        }, sort_keys=True)
        return hashlib.sha256(block_string.encode()).hexdigest()

class Blockchain:
    def __init__(self):
        self.chain = [self.create_genesis_block()]
    
    def create_genesis_block(self):
        """Create the first block in the blockchain"""
        return Block(0, time.time(), "Genesis Block", "0")
    
    def get_latest_block(self):
        """Get the most recent block in the chain"""
        return self.chain[-1]
    
    def add_block(self, data):
        """Add a new block to the blockchain"""
        previous_block = self.get_latest_block()
        new_index = previous_block.index + 1
        new_timestamp = time.time()
        new_block = Block(new_index, new_timestamp, data, previous_block.hash)
        self.chain.append(new_block)
        return new_block
    
    def is_chain_valid(self):
        """Validate the entire blockchain"""
        for i in range(1, len(self.chain)):
            current_block = self.chain[i]
            previous_block = self.chain[i-1]
            
            # Check if current block's hash is valid
            if current_block.hash != current_block.calculate_hash():
                return False
            
            # Check if current block points to previous block
            if current_block.previous_hash != previous_block.hash:
                return False
        
        return True
    
    def find_qr_record(self, merchant_id):
        """Find QR code record in blockchain by merchant ID"""
        for block in self.chain:
            if isinstance(block.data, dict) and block.data.get('type') == 'qr_code':
                if block.data.get('merchant_id') == merchant_id:
                    return block.data
        return None
    
    def validate_qr_code(self, qr_data):
        """Validate QR code against blockchain records"""
        try:
            # Parse QR data (expecting JSON format)
            qr_info = json.loads(qr_data)
            merchant_id = qr_info.get('merchant_id')
            
            if not merchant_id:
                return False, "Invalid QR code format"
            
            # Find merchant record in blockchain
            blockchain_record = self.find_qr_record(merchant_id)
            
            if not blockchain_record:
                return False, "QR code not found in blockchain"
            
            # Validate QR code data matches blockchain record
            if (blockchain_record.get('merchant_id') == qr_info.get('merchant_id') and
                blockchain_record.get('merchant_email') == qr_info.get('merchant_email')):
                return True, "QR code is valid"
            else:
                return False, "QR code data doesn't match blockchain record"
                
        except json.JSONDecodeError:
            return False, "Invalid QR code format"
        except Exception as e:
            return False, f"Validation error: {str(e)}"
    
    def get_chain_data(self):
        """Get all blockchain data for display"""
        chain_data = []
        for block in self.chain:
            chain_data.append({
                'index': block.index,
                'timestamp': datetime.fromtimestamp(block.timestamp).strftime('%Y-%m-%d %H:%M:%S'),
                'data': block.data,
                'previous_hash': block.previous_hash,
                'hash': block.hash
            })
        return chain_data

# Global blockchain instance
secure_blockchain = Blockchain()